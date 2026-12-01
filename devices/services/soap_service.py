import xml.etree.ElementTree as ET

import requests
from .network_service import validate_connection_destination
from .credential_service import (
    get_connection_password,
)


SOAP_NAMESPACE = (
    "http://schemas.xmlsoap.org/soap/envelope/"
)

SERVICE_NAMESPACE = "http://tempuri.org/"


# =================================================
# VALIDATE DEVICE CONNECTION
# =================================================

def get_soap_connection(device):

    if not device.tenant_id:
        raise RuntimeError("Device tenant is missing.")

    if not device.is_active:
        raise RuntimeError("Device is inactive.")

    connection = device.connection

    if connection is None:
        raise RuntimeError("Device connection is not configured.")

    if connection.tenant_id != device.tenant_id:
        raise RuntimeError("Invalid device connection.")

    if not connection.is_active:
        raise RuntimeError("Connection is inactive.")

    if connection.connection_type != "SOAP":
        raise RuntimeError("Device is not a SOAP device.")

    if not all([
        connection.soap_url,
        connection.soap_username,
        device.location,
    ]):
        raise RuntimeError("SOAP configuration is incomplete.")

    validate_connection_destination(
        tenant_id=device.tenant_id,
        connection_type="SOAP",
        soap_url=connection.soap_url,
    )

    return connection

# =================================================
# SOAP REQUEST
# =================================================

def call_essl(device, method, parameters):

    connection = get_soap_connection(device)

    password = get_connection_password(
        connection
    )

    parameters = {
        "UserName": connection.soap_username,
        "Password": password,
        **parameters,
    }

    envelope = ET.Element(
        f"{{{SOAP_NAMESPACE}}}Envelope"
    )

    body = ET.SubElement(
        envelope,
        f"{{{SOAP_NAMESPACE}}}Body"
    )

    operation = ET.SubElement(
        body,
        f"{{{SERVICE_NAMESPACE}}}{method}"
    )

    for key, value in parameters.items():

        element = ET.SubElement(
            operation,
            f"{{{SERVICE_NAMESPACE}}}{key}"
        )

        element.text = str(value)

    payload = ET.tostring(
        envelope,
        encoding="utf-8",
        xml_declaration=True
    )

    try:

        response = requests.post(
            connection.soap_url,
            data=payload,
            headers={
                "Content-Type": (
                    "text/xml; charset=utf-8"
                ),
                "SOAPAction": (
                    f'"{SERVICE_NAMESPACE}{method}"'
                ),
            },
            timeout=min(
                max(connection.timeout, 1),
                60
            ),
            allow_redirects=False
        )

    except requests.RequestException:

        raise RuntimeError(
            "Unable to connect to eSSL server."
        ) from None

    if 300 <= response.status_code < 400:

        raise RuntimeError(
            "Unexpected SOAP redirect."
        )

    try:

        root = ET.fromstring(
            response.content
        )

    except ET.ParseError:

        raise RuntimeError(
            "Invalid SOAP response."
        ) from None

    fault = root.find(
        f".//{{{SOAP_NAMESPACE}}}Fault"
    )

    if fault is not None:

        raise RuntimeError(
            f"eSSL SOAP fault during {method}."
        )

    if not response.ok:

        raise RuntimeError(
            f"eSSL returned HTTP {response.status_code}."
        )

    result = root.find(
        f".//{{{SERVICE_NAMESPACE}}}{method}Result"
    )

    if result is None:

        raise RuntimeError(
            f"Missing {method}Result in SOAP response."
        )

    return (result.text or "").strip()


# =================================================
# GET EMPLOYEE CODES
# =================================================

def get_employee_codes(device):

    result = call_essl(
        device,
        "GetEmployeeCodes",
        {
            "EmployeeLocation": device.location,
        }
    )

    if not result:
        return []

    return list(dict.fromkeys(
        code.strip()
        for code in result.split(",")
        if code.strip()
    ))


# =================================================
# GET EMPLOYEE DETAILS
# =================================================

def get_employee_details(device, employee_code):

    result = call_essl(
        device,
        "GetEmployeeDetails",
        {
            "EmployeeCode": str(employee_code),
        }
    )

    details = {}

    for item in result.split(","):

        key, separator, value = item.partition("=")

        if separator:

            details[key.strip()] = value.strip()

    if not details.get("EmployeeName"):

        raise RuntimeError(
            "Employee details are unavailable."
        )

    return {
        "employee_code": str(employee_code),
        "name": details.get("EmployeeName", ""),
        "location": details.get("EmployeeLocation", ""),
        "role": details.get("EmployeeRole", ""),
    }


# =================================================
# GET ALL EMPLOYEES
# =================================================

def get_all_employee_details(device):

    employee_codes = get_employee_codes(device)

    employees = []
    errors = []

    for code in employee_codes:

        try:

            employees.append(
                get_employee_details(device, code)
            )

        except Exception:

            errors.append({
                "employee_code": code,
                "error": "Unable to retrieve employee.",
            })

    return {
        "total_codes": len(employee_codes),
        "successful": len(employees),
        "failed": len(errors),
        "employees": employees,
        "errors": errors,
    }


# =================================================
# REGISTER EMPLOYEE
# =================================================

def add_essl_employee(
    device,
    employee_code,
    employee_name,
    employee_role="",
    verification_type="",
):

    result = call_essl(
        device,
        "UpdateEmployee",
        {
            "EmployeeCode": str(employee_code),
            "EmployeeName": employee_name,
            "EmployeeLocation": device.location,
            "EmployeeRole": employee_role,
            "EmployeeVerificationType": verification_type,
        }
    )

    if not result:

        raise RuntimeError(
            "eSSL returned an empty response."
        )

    return result


# =================================================
# FETCH ATTENDANCE
# =================================================

def get_attendance_logs(device, log_date):

    return call_essl(
        device,
        "GetDeviceLogs",
        {
            "Location": device.location,
            "LogDate": log_date.strftime("%Y-%m-%d"),
        }
    )