from adminapp.models import Attendance, BiometricConnection, BiometricEmployeeMapping
from django.db.models import Q


def cleanup_unused_connection(connection_id, user, *, authorized=False):
    """Delete a directory only when no device or attendance still references it.

    Caller must hold the tenant transaction lock and establish directory
    permission before removing the device or changing its connection.
    Returns (deleted_mapping_count, connection_deleted).
    """
    if not authorized or not connection_id:
        return 0, False
    connection = BiometricConnection.objects.select_for_update().filter(
        pk=connection_id, tenant_id=user.tenant_id
    ).first()
    if connection is None or connection.devices.exists():
        return 0, False
    if Attendance.objects.filter(
        Q(connection_id=connection_id) |
        Q(biometric_mapping__connection_id=connection_id)
    ).exists():
        return 0, False
    all_mappings = BiometricEmployeeMapping.objects.filter(connection_id=connection_id)
    if all_mappings.exclude(tenant_id=user.tenant_id).exists():
        return 0, False
    if user.role == "BRANCH_ADMIN" and all_mappings.filter(
        (Q(member__isnull=False) & (~Q(member__tenant_id=user.tenant_id) | ~Q(member__branch_id=user.branch_id))) |
        (Q(staff__isnull=False) & (~Q(staff__tenant_id=user.tenant_id) | ~Q(staff__branch_id=user.branch_id)))
    ).exists():
        return 0, False
    if user.role not in ("TENANT_ADMIN", "BRANCH_ADMIN"):
        return 0, False
    count = all_mappings.count()
    all_mappings.delete()
    connection.delete()
    return count, True
