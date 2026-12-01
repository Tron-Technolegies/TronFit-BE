import logging

from django.db import transaction, IntegrityError
from django.db.models import Q

from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from adminapp.models import (
    BiometricEmployeeMapping,
    Attendance,
    Member,
    Staffs,
    Tenant,
)

from .permissions import (
    DeviceManagePermission,
    get_device_queryset,
    connection_in_branch,
)

from .serializers import (
    BiometricEmployeeMappingSerializer,
)

from .services.employee_service import (
    fetch_device_employees,
    sync_device_employees,
    EmployeeMigrationPending,
)


logger = logging.getLogger(__name__)


# =================================================
# FETCH EMPLOYEES
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def device_employees(request, device_id):

    device = get_device_queryset(
        request.user
    ).filter(
        pk=device_id,
        is_active=True,
    ).first()

    if device is None:

        return Response({
            "error": "Device not found."
        }, status=404)

    if not connection_in_branch(device.connection, request.user):
        return Response({"error": "Shared employee directory requires tenant administrator access."}, status=403)
    try:

        result = fetch_device_employees(device)

        return Response({
            "device_id": device.pk,
            "device_name": device.name,
            "connection_id": device.connection_id,
            **result,
        })

    except Exception:

        logger.exception(
            "Employee fetch failed for device %s",
            device_id,
        )

        return Response({
            "error": "Unable to fetch device employees."
        }, status=502)


# =================================================
# SYNC EMPLOYEES
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def sync_employees(request, device_id):

    device = get_device_queryset(
        request.user
    ).filter(
        pk=device_id,
        is_active=True,
    ).first()

    if device is None:

        return Response({
            "error": "Device not found."
        }, status=404)

    if not connection_in_branch(device.connection, request.user):
        return Response({"error": "Shared employee directory requires tenant administrator access."}, status=403)
    try:

        result = sync_device_employees(device, user=request.user)

        return Response({
            "message": (
                "Employee synchronization finished with errors."
                if result["failed_count"]
                else "Employee synchronization completed."
            ),
            **result,
        })

    except EmployeeMigrationPending as exc:

        return Response({
            "error": str(exc)
        }, status=409)

    except Exception:

        logger.exception(
            "Employee sync failed for device %s",
            device_id,
        )

        return Response({
            "error": "Employee synchronization failed."
        }, status=502)


# =================================================
# LIST EMPLOYEE MAPPINGS
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def list_biometric_mappings(request):

    user = request.user

    mappings = (
        BiometricEmployeeMapping.objects.filter(
            tenant_id=user.tenant_id,
        ).filter(
            Q(connection__isnull=True)
            | Q(connection__tenant_id=user.tenant_id)
        ).filter(
            Q(member__isnull=True)
            | Q(member__tenant_id=user.tenant_id)
        ).filter(
            Q(staff__isnull=True)
            | Q(staff__tenant_id=user.tenant_id)
        ).select_related(
            "member",
            "staff",
            "connection",
        )
    )

    if user.role == "BRANCH_ADMIN":
        allowed = [c for c in get_device_queryset(user).values_list("connection_id", flat=True).distinct() if c]
        from adminapp.models import BiometricConnection
        allowed = [c.pk for c in BiometricConnection.objects.filter(pk__in=allowed) if connection_in_branch(c,user)]
        mappings = mappings.filter(connection_id__in=allowed)

    search = request.query_params.get(
        "search", ""
    ).strip()

    connection_id = request.query_params.get(
        "connection_id"
    )

    if connection_id:

        try:

            connection_id = int(connection_id)

        except (ValueError, TypeError):

            return Response({
                "error": "Invalid connection ID."
            }, status=400)

        mappings = mappings.filter(
            connection_id=connection_id
        )

    if search:

        mappings = mappings.filter(
            Q(essl_employee_code__icontains=search)
            | Q(essl_employee_name__icontains=search)
            | Q(member__name__icontains=search)
            | Q(staff__name__icontains=search)
        )

    mappings = mappings.order_by(
        "essl_employee_code",
        "id",
    )

    return Response(
        BiometricEmployeeMappingSerializer(
            mappings,
            many=True,
        ).data
    )


# =================================================
# LINK EMPLOYEE
# =================================================

@api_view(["PATCH"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def link_biometric_employee(request, mapping_id):

    user = request.user

    member_id = request.data.get("member_id")
    staff_id = request.data.get("staff_id")

    if bool(member_id) == bool(staff_id):

        return Response({
            "error": "Provide either member_id or staff_id."
        }, status=400)

    if member_id and (
        isinstance(member_id, bool)
        or not isinstance(member_id, (str, int))
    ):

        return Response({
            "error": "Invalid member ID."
        }, status=400)

    if staff_id and (
        isinstance(staff_id, bool)
        or not isinstance(staff_id, (str, int))
    ):

        return Response({
            "error": "Invalid staff ID."
        }, status=400)

    try:

        with transaction.atomic():

            Tenant.objects.select_for_update().get(
                pk=user.tenant_id
            )

            mapping = (
                BiometricEmployeeMapping.objects
                .select_for_update()
                .filter(
                    pk=mapping_id,
                    tenant_id=user.tenant_id,
                ).first()
            )

            if mapping is None:

                return Response({
                    "error": "Employee mapping not found."
                }, status=404)

            if not mapping.connection_id:

                return Response({
                    "error": "Employee mapping migration is pending."
                }, status=409)

            if mapping.connection.tenant_id != user.tenant_id:

                return Response({
                    "error": "Invalid mapping connection."
                }, status=409)

            if not connection_in_branch(mapping.connection, user):
                return Response({"error": "Mapping not accessible."}, status=403)
            member = None
            staff = None

            if member_id:

                member = Member.objects.filter(
                    pk=member_id,
                    tenant_id=user.tenant_id,
                ).first()

                if member is None:

                    return Response({
                        "error": "Member not found."
                    }, status=404)

            else:

                staff = Staffs.objects.filter(
                    pk=staff_id,
                    tenant_id=user.tenant_id,
                ).first()

                if staff is None:

                    return Response({
                        "error": "Staff not found."
                    }, status=404)

            if user.role == "BRANCH_ADMIN" and ((member and member.branch_id != user.branch_id) or (staff and staff.branch_id != user.branch_id)):
                return Response({"error": "Person is outside your branch."}, status=403)
            new_member_id = member.pk if member else None
            new_staff_id = staff.pk if staff else None

            identity_changed = (
                mapping.member_id != new_member_id
                or mapping.staff_id != new_staff_id
            )

            already_linked = bool(
                mapping.member_id or mapping.staff_id
            )

            has_attendance = Attendance.objects.filter(
                biometric_mapping_id=mapping.pk
            ).exists()

            # Allow initial linking of unlinked punches.
            # Prevent changing an existing person's history.

            if (
                identity_changed
                and already_linked
                and has_attendance
            ):

                return Response({
                    "error": (
                        "Cannot reassign an employee mapping "
                        "with existing attendance history."
                    )
                }, status=409)

            mapping.member = member
            mapping.staff = staff

            mapping.save(
                update_fields=["member", "staff"]
            )

    except (ValueError, TypeError, OverflowError):

        return Response({
            "error": "Invalid member or staff ID."
        }, status=400)

    except IntegrityError:

        return Response({
            "error": "Unable to link employee."
        }, status=409)

    return Response({
        "message": "Employee linked successfully.",
        "mapping": BiometricEmployeeMappingSerializer(
            mapping
        ).data,
    })


# =================================================
# UNLINK EMPLOYEE
# =================================================

@api_view(["PATCH"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def unlink_biometric_employee(request, mapping_id):

    user = request.user

    with transaction.atomic():

        Tenant.objects.select_for_update().get(
            pk=user.tenant_id
        )

        mapping = (
            BiometricEmployeeMapping.objects
            .select_for_update()
            .filter(
                pk=mapping_id,
                tenant_id=user.tenant_id,
            ).first()
        )

        if mapping is None:

            return Response({
                "error": "Employee mapping not found."
            }, status=404)

        if not mapping.connection_id:

            return Response({
                "error": "Employee mapping migration is pending."
            }, status=409)

        if mapping.connection.tenant_id != user.tenant_id:

            return Response({
                "error": "Invalid mapping connection."
            }, status=409)

        if not connection_in_branch(mapping.connection, user):
            return Response({"error": "Mapping not accessible."}, status=403)

        if (
            mapping.member_id or mapping.staff_id
        ) and Attendance.objects.filter(
            biometric_mapping_id=mapping.pk
        ).exists():

            return Response({
                "error": (
                    "Cannot unlink an employee with "
                    "existing attendance history."
                )
            }, status=409)

        mapping.member = None
        mapping.staff = None

        mapping.save(
            update_fields=["member", "staff"]
        )

    return Response({
        "message": "Employee unlinked successfully.",
        "mapping": BiometricEmployeeMappingSerializer(
            mapping
        ).data,
    })