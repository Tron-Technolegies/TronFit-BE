from django.db.models import Q
from rest_framework.permissions import BasePermission
from adminapp.models import BiometricDevice, Branch, BiometricConnection, BiometricEmployeeMapping


def has_valid_tenant(user):
    return bool(user.is_authenticated and user.is_active and getattr(user, 'tenant_id', None) and user.tenant.is_active)


def has_valid_branch(user):
    return Branch.objects.filter(pk=getattr(user, 'branch_id', None), tenant_id=user.tenant_id, is_active=True).exists()


class DeviceReadPermission(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return has_valid_tenant(u) and (u.role == 'TENANT_ADMIN' or (u.role in ('BRANCH_ADMIN', 'STAFF') and has_valid_branch(u)))


class DeviceManagePermission(DeviceReadPermission):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role in ('TENANT_ADMIN', 'BRANCH_ADMIN')


def get_device_queryset(user, include_deleted=False):
    if not has_valid_tenant(user):
        return BiometricDevice.objects.none()
    qs = BiometricDevice.objects.filter(tenant_id=user.tenant_id).filter(Q(branch__isnull=True) | Q(branch__tenant_id=user.tenant_id)).filter(Q(connection__isnull=True) | Q(connection__tenant_id=user.tenant_id)).select_related('branch', 'connection')
    if not include_deleted or user.role == 'STAFF':
        qs = qs.filter(is_deleted=False)
    if user.role == 'TENANT_ADMIN':
        return qs
    if user.role in ('BRANCH_ADMIN', 'STAFF') and has_valid_branch(user):
        return qs.filter(branch_id=user.branch_id)
    return qs.none()


def connection_in_branch(connection, user):
    # A shared directory cannot be administered by a branch user unless all
    # devices and linked people belong to that branch.
    if connection is None or connection.tenant_id != user.tenant_id:
        return False
    if user.role == 'TENANT_ADMIN':
        return True
    if user.role != 'BRANCH_ADMIN':
        return False
    directories = BiometricConnection.objects.filter(pk=connection.pk)
    if connection.connection_type == 'SOAP':
        directories = BiometricConnection.objects.filter(tenant_id=user.tenant_id, connection_type='SOAP', soap_url=connection.soap_url)
    devices = BiometricDevice.objects.filter(connection__in=directories)
    mappings = BiometricEmployeeMapping.objects.filter(connection__in=directories)
    return (devices.filter(branch_id=user.branch_id, is_deleted=False).exists()
            and not devices.exclude(branch_id=user.branch_id).exists()
            and not mappings.filter(Q(member__isnull=False) & (~Q(member__branch_id=user.branch_id) | ~Q(member__tenant_id=user.tenant_id)) | Q(staff__isnull=False) & (~Q(staff__branch_id=user.branch_id) | ~Q(staff__tenant_id=user.tenant_id))).exists())
