import logging

from django.utils import timezone
from django.db import transaction

from adminapp.models import (
    BiometricEmployeeMapping,
    BiometricDevice,
    Tenant,
)

from .soap_service import (
    get_all_employee_details,
)

from .tcp_service import (
    get_tcp_employees,
)

from .isapi_service import (
    get_isapi_employees,
)

from .device_validation_service import (
    validate_device_configuration,
    validate_configuration_snapshot,
)

from ..permissions import connection_in_branch


logger = logging.getLogger(__name__)


# =================================================
# LEGACY MAPPING EXCEPTION
# =================================================

class EmployeeMigrationPending(Exception):

    pass


# =================================================
# VALIDATE DEVICE
# =================================================

def validate_device(device):

    return validate_device_configuration(
        device
    )


# =================================================
# NORMALIZE EMPLOYEE RECORDS
# =================================================

def normalize_employees(result):

    employees = {}
    conflicts = set()

    errors = list(
        result.get("errors", [])
    )

    duplicates = 0

    for employee in result.get("employees", []):

        code = str(
            employee.get("employee_code") or ""
        ).strip()

        name = str(
            employee.get("name") or ""
        ).strip()

        location = str(
            employee.get("location") or ""
        ).strip()

        # Validate employee information.

        if (
            not code
            or len(code) > 100
            or len(name) > 255
        ):

            errors.append({
                "employee_code": code,
                "error": "Invalid employee record.",
            })

            continue

        # Skip previously conflicting employee codes.

        if code in conflicts:

            continue

        # Handle duplicate employee codes.

        if code in employees:

            old = employees[code]

            if (
                old["name"].casefold(),
                old["location"].casefold(),
            ) != (
                name.casefold(),
                location.casefold(),
            ):

                conflicts.add(code)

                employees.pop(code)

                errors.append({
                    "employee_code": code,
                    "error": "Conflicting employee codes.",
                })

            else:

                duplicates += 1

            continue

        employees[code] = {
            **employee,
            "employee_code": code,
            "name": name,
            "location": location,
        }

    return {
        "total_codes": result.get(
            "total_codes",
            0,
        ),
        "successful": len(employees),
        "failed": len(errors),
        "duplicates": duplicates,
        "employees": list(employees.values()),
        "errors": errors,
    }


# =================================================
# FETCH DEVICE EMPLOYEES
# =================================================

def fetch_device_employees(device):

    connection = validate_device(
        device
    )

    # =============================================
    # eSSL SOAP
    # =============================================

    if connection.connection_type == "SOAP":

        result = get_all_employee_details(
            device
        )

    # =============================================
    # DIRECT TCP/IP
    # =============================================

    elif connection.connection_type == "TCP":

        result = get_tcp_employees(
            device
        )

    # =============================================
    # HIKVISION ISAPI
    # =============================================

    elif connection.connection_type == "ISAPI":

        employees = get_isapi_employees(
            device
        )

        # Convert ISAPI employee list into the
        # existing common synchronization format.

        result = {
            "total_codes": len(employees),
            "successful": len(employees),
            "failed": 0,
            "employees": employees,
            "errors": [],
        }

    # =============================================
    # UNSUPPORTED CONNECTION TYPE
    # =============================================

    else:

        raise RuntimeError(
            "Unsupported connection type."
        )

    return normalize_employees(
        result
    )


# =================================================
# CHECK LEGACY EMPLOYEE MAPPINGS
# =================================================

def check_legacy_mappings(tenant_id):

    if BiometricEmployeeMapping.objects.filter(
        tenant_id=tenant_id,
        connection__isnull=True,
    ).exists():

        raise EmployeeMigrationPending(
            "Assign legacy mappings to their correct "
            "connections before synchronization."
        )


# =================================================
# SYNCHRONIZE DEVICE EMPLOYEES
# =================================================

def sync_device_employees(
    device,
    user=None,
):

    connection = validate_device(
        device
    )

    # Validate directory access before contacting
    # the external biometric device.

    if (
        user is not None
        and (
            user.tenant_id != device.tenant_id
            or not connection_in_branch(
                connection,
                user,
            )
        )
    ):

        raise RuntimeError(
            "Employee directory access denied."
        )

    check_legacy_mappings(
        device.tenant_id
    )

    result = fetch_device_employees(
        device
    )

    created = 0
    updated = 0

    failed = list(
        result["errors"]
    )

    with transaction.atomic():

        # Prevent concurrent tenant configuration
        # changes during synchronization.

        Tenant.objects.select_for_update().get(
            pk=device.tenant_id
        )

        check_legacy_mappings(
            device.tenant_id
        )

        current = (
            BiometricDevice.objects
            .select_related(
                "connection",
                "branch",
            )
            .select_for_update(
                of=("self",)
            )
            .get(
                pk=device.pk,
                tenant_id=device.tenant_id,
            )
        )

        validate_device(
            current
        )

        validate_configuration_snapshot(
            device,
            current,
        )

        # Recheck permissions after fetching data.

        if (
            user is not None
            and not connection_in_branch(
                current.connection,
                user,
            )
        ):

            raise RuntimeError(
                "Employee directory access changed."
            )

        # =========================================
        # SAVE EMPLOYEE MAPPINGS
        # =========================================

        for employee in result["employees"]:

            code = employee["employee_code"]

            name = employee["name"]

            try:

                with transaction.atomic():

                    existing = (
                        BiometricEmployeeMapping.objects
                        .select_for_update()
                        .filter(
                            tenant_id=device.tenant_id,
                            connection_id=device.connection_id,
                            essl_employee_code=code,
                        )
                        .first()
                    )

                    # =============================
                    # UPDATE EXISTING EMPLOYEE
                    # =============================

                    if existing:

                        old = (
                            existing.essl_employee_name
                            or ""
                        ).strip()

                        # Protect existing member
                        # and staff mappings.

                        if (
                            (
                                existing.member_id
                                or existing.staff_id
                            )
                            and old
                            and name
                            and old.casefold()
                            != name.casefold()
                        ):

                            failed.append({
                                "employee_code": code,
                                "error": (
                                    "Employee name conflicts "
                                    "with linked mapping."
                                ),
                            })

                            continue

                        if name:

                            existing.essl_employee_name = (
                                name
                            )

                        existing.last_synced_at = (
                            timezone.now()
                        )

                        existing.save(
                            update_fields=[
                                "essl_employee_name",
                                "last_synced_at",
                            ]
                        )

                        updated += 1

                    # =============================
                    # CREATE NEW EMPLOYEE
                    # =============================

                    else:

                        BiometricEmployeeMapping.objects.create(
                            tenant_id=device.tenant_id,
                            connection_id=device.connection_id,
                            essl_employee_code=code,
                            essl_employee_name=name,
                            last_synced_at=timezone.now(),
                            is_active=True,
                        )

                        created += 1

            except Exception:

                logger.exception(
                    "Employee synchronization failed "
                    "for device %s",
                    device.pk,
                )

                failed.append({
                    "employee_code": code,
                    "error": (
                        "Employee synchronization failed."
                    ),
                })

    # =============================================
    # SYNCHRONIZATION RESPONSE
    # =============================================

    return {
        "device_id": device.pk,
        "device_name": device.name,
        "connection_id": device.connection_id,
        "total_codes": result["total_codes"],
        "created": created,
        "updated": updated,
        "synced": created + updated,
        "duplicates": result["duplicates"],
        "failed_count": len(failed),
        "failed": failed,
    }