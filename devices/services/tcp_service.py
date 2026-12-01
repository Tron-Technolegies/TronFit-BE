import logging

from zk import ZK
from .network_service import validate_connection_destination
from .credential_service import get_connection_password


logger = logging.getLogger(__name__)


# =================================================
# VALIDATE TCP CONFIGURATION
# =================================================

def get_tcp_connection(device):

    connection = device.connection

    if not device.tenant_id:
        raise RuntimeError("Device tenant is missing.")

    if not device.is_active:
        raise RuntimeError("Device is inactive.")

    if connection is None:
        raise RuntimeError("Connection is not configured.")

    if connection.tenant_id != device.tenant_id:
        raise RuntimeError("Invalid device connection.")

    if not connection.is_active:
        raise RuntimeError("Connection is inactive.")

    if connection.connection_type != "TCP":
        raise RuntimeError("Not a TCP device.")

    if not connection.ip_address:
        raise RuntimeError("IP address is missing.")

    if not 1 <= connection.port <= 65535:
        raise RuntimeError("Invalid device port.")

    validate_connection_destination(
        tenant_id=device.tenant_id,
        connection_type="TCP",
        ip_value=connection.ip_address,
        port=connection.port,
    )

    return connection
# =================================================
# DISCONNECT DEVICE
# =================================================

def disconnect_device(conn):

    if conn is not None:

        try:
            conn.disconnect()

        except Exception:
            logger.warning(
                "Unable to disconnect biometric device."
            )


# =================================================
# CONNECT AND VERIFY PHYSICAL DEVICE
# =================================================

def connect_device(device):

    connection = get_tcp_connection(device)

    try:

        password = int(
            get_connection_password(connection)
        )

    except ValueError:

        raise RuntimeError(
            "TCP communication password must be numeric."
        ) from None

    zk = ZK(
        connection.ip_address,
        port=connection.port,
        timeout=min(max(connection.timeout, 1), 60),
        password=password,
        force_udp=False,
        ommit_ping=True,
    )

    conn = None

    try:

        conn = zk.connect()

        actual_serial = str(
            conn.get_serialnumber() or ""
        ).strip()

        expected_serial = (
            device.serial_number.strip()
        )

        if (
            not actual_serial
            or actual_serial.casefold()
            != expected_serial.casefold()
        ):

            raise RuntimeError(
                "Connected device serial number does not match."
            )

        return conn

    except Exception:

        disconnect_device(conn)

        raise


# =================================================
# TEST TCP CONNECTION
# =================================================

def test_tcp_connection(device):

    conn = connect_device(device)

    try:

        return {
            "connected": True,
            "physical_device_verified": True,
            "serial_number": conn.get_serialnumber(),
            "device_name": conn.get_device_name(),
            "firmware_version": conn.get_firmware_version(),
        }

    finally:

        disconnect_device(conn)


# =================================================
# FETCH TCP EMPLOYEES
# =================================================

def get_tcp_employees(device):

    conn = connect_device(device)

    try:

        users = conn.get_users()

        employees = []

        for user in users:

            code = str(user.user_id).strip()

            if not code:
                continue

            employees.append({
                "employee_code": code,
                "name": user.name or "",
                "location": device.location,
            })

        return {
            "total_codes": len(employees),
            "successful": len(employees),
            "failed": 0,
            "employees": employees,
            "errors": [],
        }

    finally:

        disconnect_device(conn)


# =================================================
# FETCH TCP ATTENDANCE
# =================================================

def get_tcp_attendance(device):

    conn = connect_device(device)

    try:

        records = conn.get_attendance()

        attendance = []

        for record in records:

            code = str(record.user_id).strip()

            if not code or not record.timestamp:
                continue

            attendance.append({
                "employee_code": code,
                "punch_time": record.timestamp,
                "punch_status": record.punch,
                "status": record.status,
                "device_id": device.pk,
            })

        return attendance

    finally:

        disconnect_device(conn)