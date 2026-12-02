import logging

from datetime import (
    datetime,
    time,
    timedelta,
    timezone as dt_timezone,
)

from django.utils import timezone
from django.db import transaction
from django.db.models import Q

from adminapp.models import (
    Attendance,
    BiometricDevice,
    BiometricEmployeeMapping,
    Tenant,
)

from .device_validation_service import validate_device_configuration, validate_configuration_snapshot
from .soap_service import get_attendance_logs
from .tcp_service import get_tcp_attendance
from .isapi_service import get_isapi_attendance
from ..permissions import connection_in_branch


logger = logging.getLogger(__name__)


# =================================================
# VALIDATE ATTENDANCE DEVICE
# =================================================

def validate_attendance_device(device):

    return validate_device_configuration(device, require_attendance=True)


# =================================================
# DEVICE TIME ZONE
# =================================================

def get_device_timezone(device):

    offset = int(device.time_zone)

    if not -720 <= offset <= 840:

        raise RuntimeError(
            "Invalid device time zone."
        )

    return dt_timezone(
        timedelta(minutes=offset)
    )


# =================================================
# NORMALIZE PUNCH TIME
# =================================================

def normalize_punch_time(punch_time, device):

    device_tz = get_device_timezone(device)

    if timezone.is_naive(punch_time):

        punch_time = timezone.make_aware(
            punch_time,
            device_tz
        )

    return punch_time.astimezone(device_tz)


# =================================================
# PARSE SOAP ATTENDANCE
# =================================================

def parse_soap_attendance(raw_logs, device, log_date):

    records = []
    errors = []
    skipped = 0

    if not raw_logs:
        return records, errors, skipped

    expected_name = (
        device.external_device_name.strip().casefold()
    )

    expected_location = (
        device.location.strip().casefold()
    )

    if not expected_name or not expected_location:

        raise RuntimeError(
            "SOAP device identification is incomplete."
        )

    # Expected eSSL format:
    # timestamp,employee_code,device_name,location,punch_type;
    #
    # This format must be confirmed against real device logs.

    for index, raw_record in enumerate(
        raw_logs.split(";"),
        start=1
    ):

        raw_record = raw_record.strip()

        if not raw_record:
            continue

        fields = [
            value.strip()
            for value in raw_record.split(",")
        ]

        if len(fields) not in [4, 5]:

            errors.append({
                "record": index,
                "error": "Invalid SOAP attendance format.",
            })

            continue

        timestamp_text = fields[0]
        employee_code = fields[1]
        device_name = fields[2]
        location = fields[3]

        punch_type = (
            fields[4]
            if len(fields) == 5 and fields[4]
            else "INOUT"
        )

        # Ignore logs belonging to other devices
        # under the same SOAP connection.

        if (
            device_name.casefold() != expected_name
            or location.casefold() != expected_location
        ):

            skipped += 1
            continue

        if not employee_code or len(employee_code) > 100:

            errors.append({
                "record": index,
                "error": "Invalid employee code.",
            })

            continue

        if len(punch_type) > 30:

            errors.append({
                "record": index,
                "error": "Invalid punch type.",
            })

            continue

        try:

            punch_time = datetime.strptime(
                timestamp_text,
                "%Y-%m-%d %H:%M:%S"
            )

            punch_time = normalize_punch_time(
                punch_time,
                device
            )

        except (ValueError, TypeError):

            errors.append({
                "record": index,
                "error": "Invalid punch timestamp.",
            })

            continue

        if punch_time.date() != log_date:

            skipped += 1
            continue

        records.append({
            "employee_code": employee_code,
            "punch_time": punch_time,
            "punch_type": punch_type,
            "raw_data": {
                "source": "SOAP",
                "device_name": device_name,
                "location": location,
            },
        })

    return records, errors, skipped


# =================================================
# NORMALIZE TCP ATTENDANCE
# =================================================

def parse_tcp_attendance(raw_records, device, log_date):

    records = []
    errors = []
    skipped = 0

    for index, record in enumerate(
        raw_records,
        start=1
    ):

        employee_code = str(
            record.get("employee_code") or ""
        ).strip()

        if not employee_code or len(employee_code) > 100:

            errors.append({
                "record": index,
                "error": "Invalid employee code.",
            })

            continue

        try:

            punch_time = normalize_punch_time(
                record["punch_time"],
                device
            )

        except (ValueError, TypeError, KeyError, AttributeError):

            errors.append({
                "record": index,
                "error": "Invalid punch timestamp.",
            })

            continue

        if punch_time.date() != log_date:

            skipped += 1
            continue

        punch_status = record.get("punch_status")

        punch_type = (
            str(punch_status)
            if punch_status is not None
            else "UNKNOWN"
        )

        records.append({
            "employee_code": employee_code,
            "punch_time": punch_time,
            "punch_type": punch_type,
            "raw_data": {
                "source": "TCP",
                "punch_status": punch_status,
                "status": record.get("status"),
                "device_name": device.name,
                "location": device.location,
            },
        })

    return records, errors, skipped


# =================================================
# FETCH DEVICE ATTENDANCE
# =================================================

def fetch_device_attendance(
    device,
    log_date,
    soap_raw_logs=None,
):

    connection = validate_attendance_device(device)

    if connection.connection_type == "SOAP":

        raw_logs = (
            soap_raw_logs
            if soap_raw_logs is not None
            else get_attendance_logs(device, log_date)
        )

        records, errors, skipped = parse_soap_attendance(
            raw_logs,
            device,
            log_date
        )

    elif connection.connection_type == "TCP":

        raw_records = get_tcp_attendance(device)

        records, errors, skipped = parse_tcp_attendance(
            raw_records,
            device,
            log_date
        )

    elif connection.connection_type == "ISAPI":

        records = get_isapi_attendance(device, log_date)
        errors = []
        skipped = 0

    else:

        raise RuntimeError(
            "Unsupported connection type."
        )

    return {
        "device_id": device.pk,
        "device_name": device.name,
        "connection_id": connection.pk,
        "connection_type": connection.connection_type,
        "count": len(records),
        "records": records,
        "errors": errors,
        "skipped": skipped,
    }


# =================================================
# SAVE DEVICE ATTENDANCE
# =================================================

def sync_device_attendance(
    device,
    log_date,
    soap_raw_logs=None,
    *,
    authorize_history=False,
    user=None,
):

    validate_attendance_device(device)

    # Prevent incorrect linking while legacy
    # employee mappings remain unassigned.

    if BiometricEmployeeMapping.objects.filter(
        tenant_id=device.tenant_id,
        connection__isnull=True
    ).exists():

        raise RuntimeError(
            "Legacy employee mapping migration is pending."
        )

    result = fetch_device_attendance(
        device,
        log_date,
        soap_raw_logs=soap_raw_logs,
    )

    created_count = 0
    duplicate_count = 0
    linked_count = 0
    unlinked_count = 0
    history_skipped = 0

    errors = list(result["errors"])

    with transaction.atomic():

        Tenant.objects.select_for_update().get(
            pk=device.tenant_id
        )

        if BiometricEmployeeMapping.objects.filter(
            tenant_id=device.tenant_id,
            connection__isnull=True
        ).exists():

            raise RuntimeError(
                "Legacy employee mapping migration is pending."
            )

        current_device = (
            BiometricDevice.objects
            .select_related("connection", "branch")
            .select_for_update(of=("self",))
            .filter(
                pk=device.pk,
                tenant_id=device.tenant_id,
                is_deleted=False,
            )
            .first()
        )

        if current_device is None:

            raise RuntimeError(
                "Device was deleted during synchronization."
            )

        validate_attendance_device(current_device)

        validate_configuration_snapshot(
            device,
            current_device
        )

        # A selected date is the whole local day, not the registration time.
        # The administrator must attest that the earlier logs belong to this
        # tenant and branch. Serial/network verification alone cannot prove
        # ownership of records made before the device was registered.
        boundary = current_device.configuration_started_at
        requested_start = datetime.combine(log_date, time.min, tzinfo=get_device_timezone(current_device))
        history_authorized = False
        if authorize_history and boundary and requested_start < boundary:
            if (user is None or user.tenant_id != current_device.tenant_id
                or user.role not in ("TENANT_ADMIN", "BRANCH_ADMIN")
                or not connection_in_branch(current_device.connection, user)):
                raise RuntimeError("Historical attendance authorization denied.")
            # Never reassign previously stored punches from another branch.
            if Attendance.objects.filter(tenant_id=current_device.tenant_id, device_id=current_device.pk).exclude(branch_id=current_device.branch_id).exists():
                raise RuntimeError("Historical attendance crosses a known branch transfer.")
            boundary = requested_start
            history_authorized = True

        # Fetch mappings once instead of querying
        # the database for every punch.

        employee_codes = {
            record["employee_code"]
            for record in result["records"]
        }

        mappings = (
            BiometricEmployeeMapping.objects.filter(
                tenant_id=device.tenant_id,
                connection_id=device.connection_id,
                essl_employee_code__in=employee_codes,
                is_active=True,
            ).filter(Q(member__isnull=True) | Q(member__tenant_id=device.tenant_id, member__branch_id=current_device.branch_id)).filter(Q(staff__isnull=True) | Q(staff__tenant_id=device.tenant_id, staff__branch_id=current_device.branch_id))
        )

        mapping_lookup = {
            mapping.essl_employee_code: mapping
            for mapping in mappings
        }

        for record in result["records"]:

            if (
                boundary and record["punch_time"] < boundary
            ):
                result["skipped"] += 1
                history_skipped += 1
                continue

            employee_code = record["employee_code"]

            mapping = mapping_lookup.get(
                employee_code
            )

            try:

                with transaction.atomic():

                    attendance, created = (
                        Attendance.objects.get_or_create(

                            tenant_id=device.tenant_id,

                            device_id=device.pk,

                            essl_employee_code=employee_code,

                            punch_time=record["punch_time"],

                            punch_type=record["punch_type"],

                            defaults={
                                "biometric_mapping": mapping,
                                "branch_id": current_device.branch_id,
                                "connection_id": current_device.connection_id,
                                "configuration_version": current_device.configuration_version,
                                "raw_data": record["raw_data"],
                            },
                        )
                    )

                    # Attach a mapping if an earlier punch
                    # was saved without one.

                    if (
                        not created
                        and attendance.biometric_mapping_id is None
                        and mapping is not None
                        and attendance.connection_id == current_device.connection_id
                        and attendance.branch_id == current_device.branch_id
                        and attendance.configuration_version == current_device.configuration_version
                    ):

                        attendance.biometric_mapping = mapping

                        attendance.save(
                            update_fields=["biometric_mapping"]
                        )

                if created:
                    created_count += 1
                else:
                    duplicate_count += 1

                if (
                    attendance.biometric_mapping_id
                    and mapping
                    and attendance.biometric_mapping_id == mapping.pk
                    and (mapping.member_id or mapping.staff_id)
                ):
                    linked_count += 1
                else:
                    unlinked_count += 1

            except Exception:

                logger.exception(
                    "Attendance storage failed for device %s",
                    device.pk
                )

                errors.append({
                    "employee_code": employee_code,
                    "error": "Unable to save attendance.",
                })

        if not errors:
            current_device.last_synced_at = timezone.now()
            fields = ["last_synced_at"]
            if history_authorized:
                current_device.configuration_started_at = boundary
                fields.append("configuration_started_at")
                logger.info("Historical attendance authorized: tenant=%s branch=%s device=%s actor=%s from=%s", current_device.tenant_id, current_device.branch_id, current_device.pk, user.pk, boundary.isoformat())
            current_device.save(update_fields=fields)

    return {
        "device_id": device.pk,
        "device_name": device.name,
        "connection_id": device.connection_id,
        "connection_type": result["connection_type"],
        "date": log_date.isoformat(),
        "total_records": result["count"],
        "created": created_count,
        "duplicates": duplicate_count,
        "linked": linked_count,
        "unlinked": unlinked_count,
        "skipped": result["skipped"],
        "history_skipped": history_skipped,
        "failed_count": len(errors),
        "errors": errors,
    }