from urllib.parse import urlsplit
from ipaddress import ip_address

from django.conf import settings
from rest_framework.exceptions import ValidationError


# =================================================
# VALIDATE CONNECTION DESTINATION
# =================================================

def validate_connection_destination(
    tenant_id,
    connection_type,
    soap_url="",
    ip_value=None,
    port=4370,
    isapi_scheme="https",
):

    # =================================================
    # SOAP CONNECTION
    # =================================================

    if connection_type == "SOAP":

        try:

            parsed = urlsplit(soap_url)

            if (
                parsed.scheme not in ["http", "https"]
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.fragment
            ):
                raise ValueError()

        except ValueError:

            raise ValidationError({
                "soap_url": "Invalid SOAP URL."
            })

    # =================================================
    # TCP / ISAPI CONNECTION
    # =================================================

    elif connection_type in ["TCP", "ISAPI"]:

        try:

            address = ip_address(ip_value)

            if (
                address.version != 4
                or address.is_loopback
                or address.is_multicast
                or address.is_unspecified
                or address.is_link_local
            ):
                raise ValueError()

        except (ValueError, TypeError):

            raise ValidationError({
                "ip_address": "Invalid IP address."
            })

        # Validate port

        try:

            port = int(port)

            if not 1 <= port <= 65535:
                raise ValueError()

        except (ValueError, TypeError, OverflowError):

            raise ValidationError({
                "port": "Invalid port number."
            })

        # =============================================
        # HIKVISION ISAPI PROTOCOL
        # =============================================

        if connection_type == "ISAPI":

            if isapi_scheme not in ["http", "https"]:

                raise ValidationError({
                    "isapi_scheme": (
                        "Invalid ISAPI protocol."
                    )
                })

    # =================================================
    # UNSUPPORTED CONNECTION
    # =================================================

    else:

        raise ValidationError({
            "connection_type": (
                "Invalid connection type."
            )
        })

    # =================================================
    # LOCAL DEVELOPMENT
    # =================================================

    # Allow dynamic destinations during isolated
    # local development.

    if getattr(
        settings,
        "BIOMETRIC_LOCAL_TESTING",
        False
    ):
        return

    # =================================================
    # PRODUCTION NETWORK SECURITY
    # =================================================

    # Prevent unrestricted network access in production.

    raise ValidationError({
        "connection": (
            "Secure device network access is not configured."
        )
    })