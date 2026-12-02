import logging

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q, F
from django.utils import timezone

from rest_framework.decorators import (
    api_view,
    permission_classes,
)

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from adminapp.models import (
    Attendance,
    BiometricEmployeeMapping,
)

from .permissions import (
    DeviceReadPermission,
    DeviceManagePermission,
    get_device_queryset,
    connection_in_branch,
)

from .services.attendance_service import (
    fetch_device_attendance,
    sync_device_attendance,
    validate_attendance_device,
)

from .services.soap_service import get_attendance_logs


logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")


# =================================================
# PARSE REQUEST DATE
# =================================================

def parse_log_date(value):

    if not value:

        return timezone.localdate(
            timezone=IST
        )

    return datetime.strptime(
        value,
        "%Y-%m-%d",
    ).date()


# =================================================
# FETCH ATTENDANCE FROM SELECTED DEVICE
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def device_attendance(request, device_id):

    user = request.user

    device = get_device_queryset(user).filter(
        pk=device_id,
        is_active=True,
        is_verified=True,
        is_attendance_device=True,
    ).first()

    if device is None:

        return Response({
            "error": "Attendance device not found."
        }, status=404)

    try:

        log_date = parse_log_date(
            request.query_params.get("date")
        )

    except (ValueError, TypeError):

        return Response({
            "error": "Invalid date. Use YYYY-MM-DD."
        }, status=400)

    try:

        result = fetch_device_attendance(
            device,
            log_date,
        )

        records = [
            {
                **record,
                "punch_time": (
                    record["punch_time"].isoformat()
                ),
            }
            for record in result["records"]
            if not device.configuration_started_at or record["punch_time"] >= device.configuration_started_at
        ]

        # Branch admins can only preview employees
        # linked to their own branch.

        if user.role == "BRANCH_ADMIN":

            allowed_codes = set(
                BiometricEmployeeMapping.objects.filter(
                    tenant_id=user.tenant_id,
                    connection_id=device.connection_id,
                    is_active=True,
                ).filter(
                    Q(
                        member__tenant_id=user.tenant_id,
                        member__branch_id=user.branch_id,
                    )
                    | Q(
                        staff__tenant_id=user.tenant_id,
                        staff__branch_id=user.branch_id,
                    )
                ).values_list(
                    "essl_employee_code",
                    flat=True,
                )
            )

            records = [
                record
                for record in records
                if record["employee_code"] in allowed_codes
            ]

            return Response({
                "device_id": device.pk,
                "device_name": device.name,
                "connection_id": device.connection_id,
                "connection_type": result["connection_type"],
                "date": log_date.isoformat(),
                "count": len(records),
                "records": records,
            })

        return Response({
            **result,
            "count": len(records),
            "date": log_date.isoformat(),
            "records": records,
        })

    except Exception:

        logger.exception(
            "Attendance fetch failed for device %s",
            device_id,
        )

        return Response({
            "error": "Unable to fetch device attendance."
        }, status=502)


# =================================================
# SYNCHRONIZE ATTENDANCE
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    DeviceManagePermission,
])
def sync_attendance(request):

    user = request.user
    authorize_history = request.data.get("authorize_history", False)
    if not isinstance(authorize_history, bool):
        return Response({"error": "authorize_history must be a boolean."}, status=400)

    try:

        log_date = parse_log_date(
            request.data.get("date")
            or request.data.get("log_date")
        )

    except (ValueError, TypeError):

        return Response({
            "error": "Invalid date. Use YYYY-MM-DD."
        }, status=400)

    # =============================================
    # CHECK LEGACY EMPLOYEE MAPPINGS
    # =============================================

    pending = BiometricEmployeeMapping.objects.filter(
        tenant_id=user.tenant_id,
        connection__isnull=True,
    ).count()

    if pending:

        return Response({
            "error": "Employee mapping migration is pending.",
            "pending_mappings": pending,
        }, status=409)

    # =============================================
    # GET ELIGIBLE DEVICES
    # =============================================

    devices = get_device_queryset(user).filter(
        is_active=True,
        is_verified=True,
        is_deleted=False,
        is_attendance_device=True,
        connection__isnull=False,
        connection__is_active=True,
        connection__tenant_id=user.tenant_id,
        branch__is_active=True,
        branch__tenant_id=user.tenant_id,
    )

    # =============================================
    # DEVICE FILTER
    # =============================================

    device_id = request.data.get("device_id")

    if device_id is not None:

        try:

            device_id = int(device_id)

        except (ValueError, TypeError, OverflowError):

            return Response({
                "error": "Invalid device ID."
            }, status=400)

        devices = devices.filter(
            pk=device_id
        )

    # =============================================
    # BRANCH FILTER
    # =============================================

    branch_id = request.data.get("branch_id")

    if branch_id not in [None, "", "all"]:

        try:

            branch_id = int(branch_id)

        except (ValueError, TypeError, OverflowError):

            return Response({
                "error": "Invalid branch ID."
            }, status=400)

        devices = devices.filter(
            branch_id=branch_id
        )

    devices = list(
        devices.order_by("id")
    )

    if not devices:

        return Response({
            "error": "No configured attendance devices found."
        }, status=404)

    # =============================================
    # INITIALIZE COUNTERS
    # =============================================

    results = []
    failed_devices = []

    total_records = 0
    total_created = 0
    total_duplicates = 0
    total_linked = 0
    total_unlinked = 0
    total_failed = 0
    total_skipped = 0
    total_history_skipped = 0

    soap_cache = {}

    # =============================================
    # SYNCHRONIZE DEVICES ONE BY ONE
    # =============================================

    for device in devices:

        try:

            connection = validate_attendance_device(
                device
            )

            if (
                user.role == "BRANCH_ADMIN"
                and connection.connection_type == "SOAP"
                and not connection_in_branch(connection, user)
            ):

                raise RuntimeError(
                    "Shared SOAP directory requires "
                    "tenant administrator synchronization."
                )

            soap_raw_logs = None

            # SOAP cache

            if connection.connection_type == "SOAP":

                cache_key = (
                    connection.pk,
                    device.location,
                    log_date,
                )

                if cache_key not in soap_cache:

                    soap_cache[cache_key] = (
                        get_attendance_logs(
                            device,
                            log_date,
                        )
                    )

                soap_raw_logs = soap_cache[cache_key]

            # Synchronize selected device

            result = sync_device_attendance(
                device,
                log_date,
                soap_raw_logs=soap_raw_logs,
                authorize_history=authorize_history,
                user=user,
            )

            # Update counters

            total_records += result["total_records"]
            total_created += result["created"]
            total_duplicates += result["duplicates"]
            total_linked += result["linked"]
            total_unlinked += result["unlinked"]
            total_failed += result["failed_count"]
            total_skipped += result.get("skipped", 0)
            total_history_skipped += result.get("history_skipped", 0)

            # Branch admin response

            if user.role == "BRANCH_ADMIN":

                results.append({
                    "device_id": device.pk,
                    "device_name": device.name,
                    "failed_count": result["failed_count"],
                    "history_restricted": bool(result.get("history_skipped", 0)),
                    "status": (
                        "partial"
                        if result["failed_count"] or result.get("history_skipped", 0)
                        else "success"
                    ),
                })

            else:

                results.append(result)

        except Exception:

            logger.exception(
                "Attendance sync failed for device %s",
                device.pk,
            )

            failed_devices.append({
                "device_id": device.pk,
                "device_name": device.name,
                "error": "Attendance synchronization failed.",
            })

    # =============================================
    # PREPARE FINAL RESPONSE
    # IMPORTANT: OUTSIDE THE FOR LOOP AND EXCEPT
    # =============================================

    has_errors = bool(
        failed_devices or total_failed
    )

    if has_errors:
        sync_message = "Attendance synchronization finished with errors."
    elif total_history_skipped:
        sync_message = "Some attendance was restricted by the historical import boundary. Authorize the history only if it belongs to this gym and branch."
    elif total_records == 0:
        sync_message = "No attendance punches found for the selected date."
    elif total_created == 0 and total_duplicates > 0:
        sync_message = "Attendance is already up to date."
    else:
        sync_message = "Attendance synchronized successfully."

    response_data = {

        "message": sync_message,

        "date": log_date.isoformat(),

        "total_devices": len(devices),

        "successful_devices": sum(
            1
            for result in results
            if result["failed_count"] == 0
        ),

        "failed_count": (
            total_failed + len(failed_devices)
        ),

        "history_restricted": bool(total_history_skipped),
        "results": results,

        "failed_devices": failed_devices,
    }

    # =============================================
    # TENANT ADMIN STATISTICS
    # =============================================

    if user.role == "TENANT_ADMIN":

        response_data.update({
            "total_records": total_records,
            "created": total_created,
            "duplicates": total_duplicates,
            "linked": total_linked,
            "unlinked": total_unlinked,
            "skipped": total_skipped,
            "history_skipped": total_history_skipped,
        })

    return Response(
        response_data,
        status=502 if not results else 200,
    )


# =================================================
# LIST STORED ATTENDANCE
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    DeviceReadPermission,
])
def list_attendance(request):

    user = request.user

    records = Attendance.objects.filter(
        tenant_id=user.tenant_id,
    ).filter(
        Q(device__isnull=True)
        | Q(device__tenant_id=user.tenant_id)
    ).filter(
        Q(device__branch__isnull=True)
        | Q(device__branch__tenant_id=user.tenant_id)
    ).filter(
        Q(biometric_mapping__isnull=True)
        | Q(biometric_mapping__tenant_id=user.tenant_id)
    ).filter(
        Q(biometric_mapping__connection__isnull=True)
        | Q(
            biometric_mapping__connection__tenant_id=
            user.tenant_id
        )
    ).filter(
        Q(biometric_mapping__member__isnull=True)
        | Q(
            biometric_mapping__member__tenant_id=
            user.tenant_id
        )
    ).filter(
        Q(biometric_mapping__staff__isnull=True)
        | Q(
            biometric_mapping__staff__tenant_id=
            user.tenant_id
        )
    ).filter(Q(branch__isnull=True) | Q(branch__tenant_id=user.tenant_id)).filter(Q(connection__isnull=True) | Q(connection__tenant_id=user.tenant_id)    ).select_related(
        "device",
        "device__branch",
        "branch",
        "biometric_mapping",
        "biometric_mapping__member",
        "biometric_mapping__staff",
    )

    # ---------------------------------------------
    # Branch permissions
    # ---------------------------------------------

    branch_user = user.role in [
        "BRANCH_ADMIN",
        "STAFF",
    ]

    if branch_user:

        records = records.filter(
            branch_id=user.branch_id,
        ).filter(

            Q(biometric_mapping__isnull=True)

            | Q(
                biometric_mapping__member__isnull=True,
                biometric_mapping__staff__isnull=True,
            )

            | Q(
                biometric_mapping__member__tenant_id=
                user.tenant_id,

                biometric_mapping__member__branch_id=
                user.branch_id,
            )

            | Q(
                biometric_mapping__staff__tenant_id=
                user.tenant_id,

                biometric_mapping__staff__branch_id=
                user.branch_id,
            )
        )

    # ---------------------------------------------
    # Branch filter
    # ---------------------------------------------

    branch_id = request.query_params.get(
        "branch_id"
    )

    if branch_id not in [None, "", "all"]:

        try:

            records = records.filter(
                branch_id=int(branch_id)
            )

        except (ValueError, TypeError, OverflowError):

            return Response({
                "error": "Invalid branch ID."
            }, status=400)

    # ---------------------------------------------
    # Device filter
    # ---------------------------------------------

    device_id = request.query_params.get(
        "device_id"
    )

    if device_id:

        try:

            records = records.filter(
                device_id=int(device_id)
            )

        except (ValueError, TypeError, OverflowError):

            return Response({
                "error": "Invalid device ID."
            }, status=400)

    # ---------------------------------------------
    # Employee filter
    # ---------------------------------------------

    employee_code = request.query_params.get(
        "employee_code"
    )

    if employee_code:

        records = records.filter(
            essl_employee_code=employee_code
        )

    if request.query_params.get("legacy_device") == "true":
        records = records.filter(device__isnull=True)
    if request.query_params.get("legacy_connection") == "true":
        records = records.filter(connection__isnull=True)

    member_id = request.query_params.get("member_id")
    staff_id = request.query_params.get("staff_id")
    if member_id and staff_id:
        return Response({"error": "Select either a member or a staff member."}, status=400)
    try:
        if member_id:
            records = records.filter(biometric_mapping__member_id=member_id)
        if staff_id:
            records = records.filter(biometric_mapping__staff_id=staff_id)
    except (ValueError, TypeError, OverflowError):
        return Response({"error": "Invalid employee ID."}, status=400)

    connection_id = request.query_params.get("connection_id")
    if connection_id:
        try:
            records = records.filter(connection_id=int(connection_id))
        except (ValueError, TypeError, OverflowError):
            return Response({"error": "Invalid connection ID."}, status=400)

    # ---------------------------------------------
    # Date and month filters
    # ---------------------------------------------

    date_value = request.query_params.get("date")
    month_value = request.query_params.get("month")

    try:

        if date_value:

            start = datetime.strptime(
                date_value,
                "%Y-%m-%d",
            ).replace(tzinfo=IST)

            end = start + timedelta(days=1)

            records = records.filter(
                punch_time__gte=start,
                punch_time__lt=end,
            )

        elif month_value:

            start = datetime.strptime(
                month_value,
                "%Y-%m",
            ).replace(tzinfo=IST)

            if start.month == 12:

                end = start.replace(
                    year=start.year + 1,
                    month=1,
                )

            else:

                end = start.replace(
                    month=start.month + 1,
                )

            records = records.filter(
                punch_time__gte=start,
                punch_time__lt=end,
            )

    except (ValueError, TypeError, OverflowError):

        return Response({
            "error": "Invalid date or month format."
        }, status=400)

    # ---------------------------------------------
    # Search
    # ---------------------------------------------

    search = request.query_params.get(
        "search", ""
    ).strip()

    if search:

        search_query = (

            Q(essl_employee_code__icontains=search)

            | Q(
                biometric_mapping__member__name__icontains=
                search
            )

            | Q(
                biometric_mapping__staff__name__icontains=
                search
            )

            | Q(device__name__icontains=search)

            | Q(device__location__icontains=search)
        )

        # Only tenant admins can search unlinked
        # biometric directory employee names.

        if not branch_user:

            search_query |= Q(
                biometric_mapping__essl_employee_name__icontains=
                search
            )

        records = records.filter(
            search_query
        )

    # ---------------------------------------------
    # Prepare response
    # ---------------------------------------------

    records = records.order_by(
        "-punch_time",
        "-id",
    )

    results = []

    for attendance in records:

        mapping = attendance.biometric_mapping
        device = attendance.device

        member = (
            mapping.member
            if mapping
            else None
        )

        staff = (
            mapping.staff
            if mapping
            else None
        )

        if member and member.tenant_id != user.tenant_id:
            member = None

        if staff and staff.tenant_id != user.tenant_id:
            staff = None

        if branch_user:

            if member and member.branch_id != user.branch_id:
                member = None

            if staff and staff.branch_id != user.branch_id:
                staff = None

        # -----------------------------------------
        # Employee name
        # -----------------------------------------

        employee_name = ""

        if member:

            employee_name = member.name

        elif staff:

            employee_name = staff.name

        elif mapping and not branch_user:

            employee_name = mapping.essl_employee_name

        # -----------------------------------------
        # Attendance response
        # -----------------------------------------

        results.append({

            "id": attendance.pk,

            "employee_code": (
                attendance.essl_employee_code
            ),

            "employee_name": employee_name,

            "member_id": (
                member.pk if member else None
            ),

            "staff_id": (
                staff.pk if staff else None
            ),

            "device_id": (
                device.pk if device else None
            ),

            "connection_id": attendance.connection_id,

            "device_name": (
                device.name if device else None
            ),

            "location": (
                device.location if device else None
            ),

            "branch_id": (
                attendance.branch_id
            ),

            "branch_name": (
                attendance.branch.name
                if attendance.branch
                else None
            ),

            "punch_time": (
                attendance.punch_time.isoformat()
            ),

            "punch_type": attendance.punch_type,

            "is_linked": bool(member or staff),

            "raw_data": {

                "device_name": (
                    device.name if device else None
                ),

                "location": (
                    device.location if device else None
                ),
            },

        })

    return Response({
        "count": len(results),
        "results": results,
    })

