import xml.etree.ElementTree as ET

from datetime import (
    datetime,
    time,
    timedelta,
    timezone as dt_timezone,
)

from uuid import uuid4

import requests

from requests.auth import HTTPDigestAuth

from .network_service import (
    validate_connection_destination,
)

from .credential_service import (
    get_connection_password,
)


# =================================================
# CONSTANTS
# =================================================

PAGE_SIZE = 30
MAX_PAGES = 10000

DEVICE_INFO_ENDPOINT = "/ISAPI/System/deviceInfo"

EMPLOYEE_SEARCH_ENDPOINT = (
    "/ISAPI/AccessControl/UserInfo/Search?format=json"
)

ATTENDANCE_SEARCH_ENDPOINT = (
    "/ISAPI/AccessControl/AcsEvent?format=json"
)

ALLOWED_ENDPOINTS = {
    ("GET", DEVICE_INFO_ENDPOINT),
    ("POST", EMPLOYEE_SEARCH_ENDPOINT),
    ("POST", ATTENDANCE_SEARCH_ENDPOINT),
}


# =================================================
# VALIDATE ISAPI CONNECTION
# =================================================

def get_isapi_connection(device):

    if not device.tenant_id:

        raise RuntimeError(
            "Device tenant is missing."
        )

    if not device.is_active or device.is_deleted:

        raise RuntimeError(
            "Device is inactive."
        )

    connection = device.connection

    if connection is None:

        raise RuntimeError(
            "Device connection is not configured."
        )

    if connection.tenant_id != device.tenant_id:

        raise RuntimeError(
            "Invalid device connection."
        )

    if not connection.is_active:

        raise RuntimeError(
            "Connection is inactive."
        )

    if (
        connection.connection_type != "ISAPI"
        or device.connection_type != "ISAPI"
    ):

        raise RuntimeError(
            "Device is not an ISAPI device."
        )

    if not all([
        connection.ip_address,
        connection.port,
        connection.isapi_username,
        connection.isapi_scheme,
    ]):

        raise RuntimeError(
            "ISAPI configuration is incomplete."
        )

    validate_connection_destination(
        tenant_id=device.tenant_id,
        connection_type="ISAPI",
        ip_value=connection.ip_address,
        port=connection.port,
        isapi_scheme=connection.isapi_scheme,
    )

    return connection


# =================================================
# ISAPI REQUEST
# =================================================

def call_isapi(
    device,
    method,
    endpoint,
    payload=None,
):

    method = method.upper()

    if (method, endpoint) not in ALLOWED_ENDPOINTS:

        raise RuntimeError(
            "Unsupported ISAPI operation."
        )

    connection = get_isapi_connection(device)

    password = get_connection_password(
        connection
    )

    base_url = (
        f"{connection.isapi_scheme}://"
        f"{connection.ip_address}:"
        f"{connection.port}"
    )

    url = f"{base_url}{endpoint}"

    timeout = min(
        max(connection.timeout, 1),
        60
    )

    try:

        with requests.Session() as session:

            session.trust_env = False

            response = session.request(
                method=method,
                url=url,
                auth=HTTPDigestAuth(
                    connection.isapi_username,
                    password,
                ),
                json=payload,
                headers={
                    "Accept": (
                        "application/json, application/xml"
                    ),
                },
                timeout=timeout,
                allow_redirects=False,
                verify=True,
            )

    except requests.Timeout:

        raise RuntimeError(
            "Hikvision device connection timed out."
        ) from None

    except requests.exceptions.SSLError:

        raise RuntimeError(
            "Hikvision HTTPS certificate verification failed."
        ) from None

    except requests.RequestException:

        raise RuntimeError(
            "Unable to connect to Hikvision device."
        ) from None

    # Prevent redirects to unauthorized destinations.

    if 300 <= response.status_code < 400:

        raise RuntimeError(
            "Unexpected ISAPI redirect."
        )

    if response.status_code == 401:

        raise RuntimeError(
            "Invalid Hikvision credentials."
        )

    if response.status_code == 403:

        raise RuntimeError(
            "Hikvision access denied."
        )

    if not response.ok:

        raise RuntimeError(
            f"Hikvision returned HTTP "
            f"{response.status_code}."
        )

    return response


# =================================================
# READ XML VALUE
# =================================================

def get_xml_value(root, field_name):

    for element in root.iter():

        tag = element.tag.split("}")[-1]

        if tag == field_name:

            return (element.text or "").strip()

    return ""


# =================================================
# VERIFY DEVICE CONNECTION
# =================================================

def test_isapi_connection(device):

    response = call_isapi(
        device,
        "GET",
        DEVICE_INFO_ENDPOINT,
    )

    try:

        root = ET.fromstring(
            response.content
        )

    except ET.ParseError:

        raise RuntimeError(
            "Invalid Hikvision device information."
        ) from None

    serial_number = get_xml_value(
        root,
        "serialNumber"
    )

    device_name = get_xml_value(
        root,
        "deviceName"
    )

    model = get_xml_value(
        root,
        "model"
    )

    firmware = get_xml_value(
        root,
        "firmwareVersion"
    )

    if not serial_number:

        raise RuntimeError(
            "Hikvision device serial number is unavailable."
        )

    if (
        serial_number.casefold()
        != device.serial_number.strip().casefold()
    ):

        raise RuntimeError(
            "Hikvision device serial number mismatch."
        )

    return {
        "connected": True,
        "connection_type": "ISAPI",
        "serial_number": serial_number,
        "device_name": device_name,
        "model": model,
        "firmware": firmware,
    }


# =================================================
# PARSE JSON RESPONSE
# =================================================

def get_json_response(response):

    try:

        data = response.json()

    except ValueError:

        raise RuntimeError(
            "Invalid Hikvision JSON response."
        ) from None

    if not isinstance(data, dict):

        raise RuntimeError(
            "Unexpected Hikvision response format."
        )

    if "statusCode" in data:

        if str(data["statusCode"]) != "1":

            raise RuntimeError(
                "Hikvision rejected the request."
            )

    return data


# =================================================
# COMMON PAGINATED SEARCH
# =================================================

def search_isapi_records(
    device,
    endpoint,
    condition_name,
    response_name,
    records_name,
    conditions=None,
):

    search_id = uuid4().hex

    position = 0

    records = []

    for _ in range(MAX_PAGES):

        payload = {
            condition_name: {
                **(conditions or {}),
                "searchID": search_id,
                "searchResultPosition": position,
                "maxResults": PAGE_SIZE,
            }
        }

        response = call_isapi(
            device=device,
            method="POST",
            endpoint=endpoint,
            payload=payload,
        )

        data = get_json_response(
            response
        )

        result = data.get(response_name)

        if not isinstance(result, dict):

            raise RuntimeError(
                "Hikvision search result is missing."
            )

        batch = result.get(
            records_name,
            []
        )

        if not isinstance(batch, list):

            raise RuntimeError(
                "Invalid Hikvision search records."
            )

        try:

            returned = int(
                result.get(
                    "numOfMatches",
                    len(batch)
                )
            )

        except (ValueError, TypeError):

            raise RuntimeError(
                "Invalid Hikvision pagination count."
            ) from None

        if returned != len(batch):

            raise RuntimeError(
                "Hikvision pagination count mismatch."
            )

        status = str(
            result.get(
                "responseStatusStrg",
                result.get("responseStatusStr", "")
            )
        ).strip().upper()

        status = status.replace("_", " ")

        records.extend(batch)

        if status in [
            "OK",
            "NO MATCH",
            "NO MATCHES",
        ]:

            return records

        if status != "MORE":

            raise RuntimeError(
                "Unexpected Hikvision search status."
            )

        if returned <= 0:

            raise RuntimeError(
                "Hikvision pagination did not advance."
            )

        position += returned

    raise RuntimeError(
        "Hikvision search exceeded pagination limit."
    )


# =================================================
# FETCH EMPLOYEES
# =================================================

def get_isapi_employees(device):

    test_isapi_connection(device)

    raw_employees = search_isapi_records(
        device=device,
        endpoint=EMPLOYEE_SEARCH_ENDPOINT,
        condition_name="UserInfoSearchCond",
        response_name="UserInfoSearch",
        records_name="UserInfo",
    )

    employees = []

    for employee in raw_employees:

        employee_code = str(
            employee.get("employeeNo") or ""
        ).strip()

        if not employee_code:

            continue

        if len(employee_code) > 100:

            raise RuntimeError(
                "Invalid Hikvision employee code."
            )

        employees.append({
            "employee_code": employee_code,
            "name": str(
                employee.get("name") or ""
            )[:255],
            "location": device.location,
            "role": str(
                employee.get("userType") or ""
            ),
        })

    return employees


# =================================================
# DEVICE TIME ZONE
# =================================================

def get_isapi_timezone(device):

    try:

        offset = int(device.time_zone)

    except (ValueError, TypeError):

        raise RuntimeError(
            "Invalid device time zone."
        ) from None

    if not -720 <= offset <= 840:

        raise RuntimeError(
            "Invalid device time zone."
        )

    return dt_timezone(
        timedelta(minutes=offset)
    )


# =================================================
# FETCH ATTENDANCE EVENTS
# =================================================

def get_isapi_attendance(
    device,
    log_date,
):

    test_isapi_connection(device)

    device_tz = get_isapi_timezone(
        device
    )

    start_time = datetime.combine(
        log_date,
        time.min,
        tzinfo=device_tz,
    )

    end_time = datetime.combine(
        log_date,
        time(23, 59, 59),
        tzinfo=device_tz,
    )

    raw_events = search_isapi_records(
        device=device,
        endpoint=ATTENDANCE_SEARCH_ENDPOINT,
        condition_name="AcsEventCond",
        response_name="AcsEvent",
        records_name="InfoList",
        conditions={
            "major": 5,
            "minor": 0,
            "startTime": start_time.isoformat(),
            "endTime": end_time.isoformat(),
        },
    )

    records = []

    for event in raw_events:

        employee_code = str(
            event.get("employeeNoString")
            or event.get("employeeNo")
            or ""
        ).strip()

        timestamp = event.get("time")

        attendance_status = str(
            event.get("attendanceStatus") or ""
        ).strip()

        # Only import explicitly identified attendance
        # events. Do not treat every access event
        # as a successful employee punch.

        if attendance_status.casefold() not in {
            "checkin",
            "checkout",
            "breakout",
            "breakin",
            "overtimein",
            "overtimeout",
        }:

            continue

        if not employee_code or not timestamp:

            continue

        if len(employee_code) > 100:

            raise RuntimeError(
                "Invalid Hikvision employee code."
            )

        try:

            punch_time = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            )

            if punch_time.tzinfo is None:

                punch_time = punch_time.replace(
                    tzinfo=device_tz
                )

            punch_time = punch_time.astimezone(
                device_tz
            )

        except (ValueError, TypeError, AttributeError):

            raise RuntimeError(
                "Invalid Hikvision attendance timestamp."
            ) from None

        if punch_time.date() != log_date:

            continue

        records.append({
            "employee_code": employee_code,
            "punch_time": punch_time,
            "punch_type": attendance_status,
            "raw_data": {
                "source": "ISAPI",
                "device_name": device.name,
                "location": device.location,
                "event_serial": event.get("serialNo"),
                "major": event.get("major"),
                "minor": event.get("minor"),
                "verification_mode": (
                    event.get("currentVerifyMode") or ""
                ),
            },
        })

    return records