# =================================================
# VALIDATE DEVICE CONFIGURATION
# =================================================

def validate_device_configuration(
    device,
    require_verified=True,
    require_attendance=False,
):

    connection = device.connection

    if (
        not device.tenant_id
        or device.is_deleted
        or not device.is_active
        or not device.branch_id
        or device.branch.tenant_id != device.tenant_id
        or not device.branch.is_active
        or connection is None
        or connection.tenant_id != device.tenant_id
        or not connection.is_active
        or connection.connection_type != device.connection_type
        or connection.connection_type not in (
            "TCP",
            "SOAP",
            "ISAPI",
        )
    ):

        raise RuntimeError(
            "Invalid device configuration."
        )

    # =============================================
    # DEVICE VERIFICATION
    # =============================================

    if require_verified and not device.is_verified:

        raise RuntimeError(
            "Test device connection before synchronization."
        )

    # =============================================
    # ATTENDANCE CONFIGURATION
    # =============================================

    if (
        require_attendance
        and not device.is_attendance_device
    ):

        raise RuntimeError(
            "Attendance synchronization disabled."
        )

    return connection


# =================================================
# VALIDATE CONFIGURATION SNAPSHOT
# =================================================

def validate_configuration_snapshot(
    original,
    current,
):

    fields = (
        "tenant_id",
        "connection_id",
        "connection_type",
        "branch_id",
        "serial_number",
        "location",
        "external_device_name",
        "time_zone",
        "configuration_version",
        "configuration_started_at",
        "is_verified",
        "is_active",
        "is_deleted",
        "is_attendance_device",
    )

    if (
        any(
            getattr(original, field) != getattr(current, field)
            for field in fields
        )
        or original.connection.updated_at
        != current.connection.updated_at
    ):

        raise RuntimeError(
            "Device configuration changed during operation."
        )