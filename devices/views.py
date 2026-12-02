import logging

from django.db import IntegrityError, transaction
from django.utils import timezone
from .services.device_validation_service import validate_device_configuration, validate_configuration_snapshot
from .permissions import connection_in_branch
from django.db.models.deletion import ProtectedError
from rest_framework.decorators import (api_view,permission_classes,)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from rest_framework import status

from adminapp.models import (Branch,Attendance,BiometricEmployeeMapping,BiometricConnection,Tenant,)
from .serializers import (BiometricDeviceSerializer,BiometricConnectionSerializer,)
from .permissions import (DeviceReadPermission,DeviceManagePermission,get_device_queryset,)

from .services.soap_service import get_employee_codes
from .services.tcp_service import test_tcp_connection
from .services.isapi_service import test_isapi_connection
from .services.connection_cleanup import cleanup_unused_connection

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([IsAuthenticated,DeviceReadPermission,])
def list_devices(request):

    devices = get_device_queryset(
        request.user
    ).order_by("-id")

    serializer = BiometricDeviceSerializer(
        devices,
        many=True,
        context={"request": request}
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated,DeviceReadPermission,])
def get_device(request, device_id):

    device = get_device_queryset(
        request.user
    ).filter(
        pk=device_id
    ).first()

    if device is None:

        return Response(
            {"error": "Device not found."},
            status=status.HTTP_404_NOT_FOUND
        )

    serializer = BiometricDeviceSerializer(
        device,
        context={"request": request}
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated,DeviceManagePermission,])
def add_device(request):

    user = request.user

    data = request.data.copy()
    if user.role == "BRANCH_ADMIN":
        data["branch"] = user.branch_id

    try:

        with transaction.atomic():

            Tenant.objects.select_for_update().get(
                pk=user.tenant_id
            )

            serializer = BiometricDeviceSerializer(
                data=data,
                context={"request": request},
            )

            serializer.is_valid(
                raise_exception=True
            )

            # Automatically creates or reuses
            # BiometricConnection inside serializer.

            device = serializer.save(
                tenant_id=user.tenant_id
            )

    except ValidationError as exc:

        return Response(
            exc.detail,
            status=status.HTTP_400_BAD_REQUEST
        )

    except IntegrityError:

        return Response({
            "error": (
                "Device registration failed. "
                "Check the serial number and existing records."
            )
        }, status=status.HTTP_409_CONFLICT)

    except (RuntimeError, ValueError):

        logger.error(
            "Biometric credential configuration failed."
        )

        return Response({
            "error": "Connection credential storage is unavailable."
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    return Response(
        {
            "message": "Device added successfully.",

            "device": BiometricDeviceSerializer(
                device,
                context={"request": request}
            ).data,
        },
        status=status.HTTP_201_CREATED
    )


@api_view(["PATCH", "PUT"])
@permission_classes([IsAuthenticated,DeviceManagePermission,])
def update_device(request, device_id):

    user = request.user

    data = request.data.copy()

    if user.role == "BRANCH_ADMIN":

        data["branch"] = user.branch_id

    try:

        with transaction.atomic():

            Tenant.objects.select_for_update().get(
                pk=user.tenant_id
            )

            device = get_device_queryset(
                user
            ).select_for_update(
                of=("self",)
            ).filter(
                pk=device_id
            ).first()

            if device is None:

                return Response(
                    {"error": "Device not found."},
                    status=status.HTTP_404_NOT_FOUND
                )

            serializer = BiometricDeviceSerializer(
                device,
                data=data,
                partial=True,
                context={"request": request}
            )

            serializer.is_valid(
                raise_exception=True
            )

            updated_device = serializer.save()

    except ValidationError as exc:

        return Response(
            exc.detail,
            status=status.HTTP_400_BAD_REQUEST
        )

    except IntegrityError:

        return Response(
            {"error": "Unable to update device."},
            status=status.HTTP_409_CONFLICT
        )

    return Response(
        {
            "message": "Device updated successfully.",

            "device": BiometricDeviceSerializer(
                updated_device,
                context={"request": request}
            ).data,
        },
        status=status.HTTP_200_OK
    )



@api_view(["DELETE"])
@permission_classes([IsAuthenticated, DeviceManagePermission])
def delete_device(request, device_id):
    user = request.user
    deleted_attendance_count = 0
    deleted_mapping_count = 0
    deleted_connections = []

    try:
        with transaction.atomic():
            Tenant.objects.select_for_update().get(pk=user.tenant_id)
            device = get_device_queryset(user, include_deleted=True).select_for_update(
                of=("self",)
            ).filter(pk=device_id).first()
            if device is None:
                return Response({"error": "Device not found."}, status=404)

            attendance = Attendance.objects.filter(tenant_id=user.tenant_id, device_id=device.pk)
            # A branch administrator may not destroy records from a previous branch.
            if user.role == "BRANCH_ADMIN" and attendance.exclude(branch_id=user.branch_id).exists():
                return Response({"error": "A tenant administrator must delete this device because it has historical records outside your branch."}, status=403)

            current_connection_id = device.connection_id
            can_cleanup_current = bool(device.connection and connection_in_branch(device.connection, user))
            connection_ids = set(attendance.exclude(connection_id=None).values_list("connection_id", flat=True))
            connection_ids.update(attendance.exclude(biometric_mapping__connection_id=None).values_list("biometric_mapping__connection_id", flat=True))
            if current_connection_id:
                connection_ids.add(current_connection_id)

            deleted_attendance_count = attendance.count()
            attendance.delete()
            device.delete()

            for connection_id in sorted(connection_ids):
                authorized = user.role == "TENANT_ADMIN" or (
                    connection_id == current_connection_id and can_cleanup_current
                )
                count, deleted = cleanup_unused_connection(connection_id, user, authorized=authorized)
                deleted_mapping_count += count
                if deleted:
                    deleted_connections.append(connection_id)

    except (ProtectedError, IntegrityError):
        logger.exception("Unable to permanently delete device %s", device_id)
        return Response({"error": "Device is linked to protected records and cannot be deleted."}, status=409)

    return Response({
        "message": "Device deleted successfully.",
        "deleted_attendance_count": deleted_attendance_count,
        "deleted_mapping_count": deleted_mapping_count,
        "connection_deleted": current_connection_id in deleted_connections,
        "deleted_connection_ids": deleted_connections,
    }, status=200)



@api_view(["GET"])
@permission_classes([IsAuthenticated,DeviceManagePermission,])
def device_branches(request):

    user = request.user

    branches = Branch.objects.filter(
        tenant_id=user.tenant_id,
        is_active=True
    )

    if user.role == "BRANCH_ADMIN":

        branches = branches.filter(
            pk=user.branch_id
        )

    branches = branches.order_by("name")

    return Response(
        list(
            branches.values(
                "id",
                "name"
            )
        ),
        status=status.HTTP_200_OK
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated,DeviceReadPermission,])
def device_kpis(request):

    devices = get_device_queryset(
        request.user
    )

    return Response(
        {
            "total": devices.count(),

            "active": devices.filter(
                is_active=True
            ).count(),

            "inactive": devices.filter(
                is_active=False
            ).count(),

            "attendance": devices.filter(
                is_attendance_device=True
            ).count(),

            "tcp_devices": devices.filter(
                connection__connection_type="TCP"
            ).count(),

            "soap_devices": devices.filter(
                connection__connection_type="SOAP"
            ).count(),

            "isapi_devices": devices.filter(
                connection__connection_type="ISAPI"
            ).count(),
        },
        status=status.HTTP_200_OK
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated,DeviceManagePermission,])
def list_connections(request):

    user = request.user

    connections = BiometricConnection.objects.filter(
        tenant_id=user.tenant_id,
        is_active=True
    )

    if user.role == "BRANCH_ADMIN":

        connections = connections.filter(
            devices__branch_id=user.branch_id,
            devices__tenant_id=user.tenant_id
        ).distinct()

    serializer = BiometricConnectionSerializer(
        connections.order_by("name"),
        many=True
    )

    return Response(
        serializer.data,
        status=status.HTTP_200_OK
    )



@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, DeviceManagePermission])
def test_device(request, device_id):
    user = request.user
    device = get_device_queryset(user).filter(pk=device_id).first()
    if not device:
        return Response({"error": "Device not found."}, status=404)
    try:
        connection = validate_device_configuration(device, require_verified=False)
        if connection.connection_type == "TCP":
            result = test_tcp_connection(device)
        elif connection.connection_type == "ISAPI":
            result = test_isapi_connection(device)
            result["physical_device_verified"] = True
        elif connection.connection_type == "SOAP":
            codes = get_employee_codes(device)
            result = {"connected": True, "physical_device_verified": False}
            if connection_in_branch(connection, user):
                result["employee_count"] = len(codes)
        else:
            raise RuntimeError("Unsupported connection type.")
        if result.get("connected") is False:
            raise RuntimeError("Connection verification failed.")
        with transaction.atomic():
            Tenant.objects.select_for_update().get(pk=user.tenant_id)
            current = get_device_queryset(user).select_for_update(of=("self",)).get(pk=device.pk)
            validate_configuration_snapshot(device, current)
            current.is_verified = True
            current.verified_at = timezone.now()
            current.save(update_fields=["is_verified", "verified_at"])
        return Response({**result, "message": "Connection test successful.", "device_id": device.pk, "connection_type": connection.connection_type, "is_verified": True})
    except Exception:
        logger.warning("Connection test failed for device %s", device_id)
        return Response({"connected": False, "error": "Unable to verify device connection."}, status=502)


@api_view(["GET"])
@permission_classes([IsAuthenticated, DeviceManagePermission])
def archived_devices(request):
    devices = get_device_queryset(request.user, include_deleted=True).filter(is_deleted=True)
    return Response(BiometricDeviceSerializer(devices, many=True, context={"request": request}).data)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated, DeviceManagePermission])
def restore_device(request, device_id):
    with transaction.atomic():
        Tenant.objects.select_for_update().get(pk=request.user.tenant_id)
        device = get_device_queryset(request.user, include_deleted=True).select_for_update(of=("self",)).filter(pk=device_id, is_deleted=True).first()
        if not device:
            return Response({"error": "Archived device not found."}, status=404)
        device.is_deleted = False
        device.deleted_at = None
        device.is_active = True
        device.is_verified = False
        device.verified_at = None
        device.save(update_fields=["is_deleted", "deleted_at", "is_active", "is_verified", "verified_at"])
    return Response({"message": "Device restored. Test connection before synchronization.", "device": BiometricDeviceSerializer(device, context={"request": request}).data})
