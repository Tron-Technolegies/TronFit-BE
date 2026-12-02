from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from rest_framework import serializers

from adminapp.models import (
    BiometricConnection,
    BiometricDevice,
    Branch,
    BiometricEmployeeMapping,
)

from .permissions import connection_in_branch
from .services.connection_cleanup import cleanup_unused_connection

from .services.credential_service import (
    encrypt_password,
    get_connection_password,
)

from .services.network_service import (
    validate_connection_destination,
)


# =================================================
# BIOMETRIC CONNECTION SERIALIZER
# =================================================

class BiometricConnectionSerializer(
    serializers.ModelSerializer
):

    class Meta:

        model = BiometricConnection

        fields = [
            "id",
            "name",
            "connection_type",
            "is_active",
        ]

        read_only_fields = fields


# =================================================
# BIOMETRIC DEVICE SERIALIZER
# =================================================

class BiometricDeviceSerializer(
    serializers.ModelSerializer
):

    branch_name = serializers.CharField(
        source="branch.name",
        read_only=True,
        default=None,
    )

    connection_name = serializers.CharField(
        source="connection.name",
        read_only=True,
        default=None,
    )

    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.none(),
        required=False,
    )

    connection_type = serializers.ChoiceField(
        choices=["TCP", "SOAP", "ISAPI"],
        required=False,
    )

    # =============================================
    # SOAP CONFIGURATION
    # =============================================

    soap_url = serializers.URLField(
        required=False,
        allow_blank=True,
        max_length=500,
        write_only=True,
    )

    soap_username = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        write_only=True,
    )

    # =============================================
    # ISAPI CONFIGURATION
    # =============================================

    isapi_username = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=255,
        write_only=True,
    )

    isapi_scheme = serializers.ChoiceField(
        choices=["http", "https"],
        required=False,
        write_only=True,
    )

    # =============================================
    # COMMON CONNECTION CONFIGURATION
    # =============================================

    password = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        max_length=255,
        write_only=True,
    )

    ip_address = serializers.IPAddressField(
        protocol="IPv4",
        required=False,
        allow_null=True,
    )

    port = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=65535,
    )

    class Meta:

        model = BiometricDevice

        fields = [
            "id",
            "name",
            "serial_number",
            "branch",
            "branch_name",
            "connection",
            "connection_name",
            "location",
            "external_device_name",
            "time_zone",
            "connection_type",

            # SOAP
            "soap_url",
            "soap_username",

            # ISAPI
            "isapi_username",
            "isapi_scheme",

            # COMMON
            "password",
            "ip_address",
            "port",
            "is_active",
            "is_attendance_device",
            "last_synced_at",
            "is_deleted",
            "deleted_at",
            "is_verified",
            "verified_at",
            "configuration_version",
            "configuration_started_at",
        ]

        read_only_fields = [
            "id",
            "connection",
            "last_synced_at",
            "is_deleted",
            "deleted_at",
            "is_verified",
            "verified_at",
            "configuration_version",
            "configuration_started_at",
        ]

        validators = []

    # =============================================
    # BRANCH QUERYSET
    # =============================================

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        request = self.context.get("request")

        if request and getattr(
            request.user,
            "tenant_id",
            None,
        ):

            user = request.user

            queryset = Branch.objects.filter(
                tenant_id=user.tenant_id,
                is_active=True,
            )

            if user.role == "BRANCH_ADMIN":

                queryset = queryset.filter(
                    pk=user.branch_id
                )

            elif user.role != "TENANT_ADMIN":

                queryset = queryset.none()

            self.fields["branch"].queryset = queryset

    # =============================================
    # RESPONSE REPRESENTATION
    # =============================================

    def to_representation(self, instance):

        data = super().to_representation(
            instance
        )

        user = getattr(
            self.context.get("request"),
            "user",
            None,
        )

        connection = instance.connection

        if (
            user
            and connection
            and connection.tenant_id == user.tenant_id
            and connection_in_branch(connection, user)
        ):

            if connection.connection_type == "SOAP":

                data["soap_url"] = (
                    connection.soap_url
                )

                data["soap_username"] = (
                    connection.soap_username
                )

            elif connection.connection_type == "ISAPI":

                data["isapi_username"] = (
                    connection.isapi_username
                )

                data["isapi_scheme"] = (
                    connection.isapi_scheme
                )

        return data

    # =============================================
    # DEVICE NAME VALIDATION
    # =============================================

    def validate_name(self, value):

        value = value.strip()

        if not value:

            raise serializers.ValidationError(
                "Device name is required."
            )

        return value

    # =============================================
    # SERIAL NUMBER VALIDATION
    # =============================================

    def validate_serial_number(self, value):

        value = value.strip()

        if not value:

            raise serializers.ValidationError(
                "Serial number is required."
            )

        queryset = BiometricDevice.objects.filter(
            tenant_id=self.context["request"].user.tenant_id,
            serial_number__iexact=value,
        )

        if self.instance:

            queryset = queryset.exclude(
                pk=self.instance.pk
            )

        if queryset.exists():

            raise serializers.ValidationError(
                "A device with this serial number "
                "is already registered."
            )

        return value

    # =============================================
    # TIME ZONE VALIDATION
    # =============================================

    def validate_time_zone(self, value):

        try:

            offset = int(value)

            if not -720 <= offset <= 840:

                raise ValueError()

        except (ValueError, TypeError):

            raise serializers.ValidationError(
                "Invalid time zone offset in minutes."
            )

        return str(offset)

    # =============================================
    # MAIN VALIDATION
    # =============================================

    def validate(self, attrs):

        user = self.context["request"].user

        device = self.instance

        connection = (
            device.connection
            if device
            else None
        )

        # -----------------------------------------
        # PERMISSION VALIDATION
        # -----------------------------------------

        if (
            user.role not in (
                "TENANT_ADMIN",
                "BRANCH_ADMIN",
            )
            or not user.tenant_id
        ):

            raise serializers.ValidationError(
                "Permission denied."
            )

        if device and (
            device.tenant_id != user.tenant_id
            or device.is_deleted
            or (
                user.role == "BRANCH_ADMIN"
                and device.branch_id != user.branch_id
            )
        ):

            raise serializers.ValidationError(
                "Invalid device."
            )

        if (
            connection
            and connection.tenant_id != user.tenant_id
        ):

            raise serializers.ValidationError(
                "Invalid connection."
            )

        # -----------------------------------------
        # BRANCH VALIDATION
        # -----------------------------------------

        branch = attrs.get(
            "branch",
            device.branch if device else None,
        )

        if (
            not branch
            or branch.tenant_id != user.tenant_id
            or not branch.is_active
            or (
                user.role == "BRANCH_ADMIN"
                and branch.pk != user.branch_id
            )
        ):

            raise serializers.ValidationError({
                "branch": (
                    "Select an authorized active branch."
                )
            })

        # -----------------------------------------
        # CONNECTION TYPE
        # -----------------------------------------

        kind = attrs.get(
            "connection_type",
            device.connection_type
            if device
            else None,
        )

        if kind not in (
            "TCP",
            "SOAP",
            "ISAPI",
        ):

            raise serializers.ValidationError({
                "connection_type": (
                    "Select TCP, SOAP or ISAPI."
                )
            })

        same = bool(
            connection
            and connection.connection_type == kind
        )

        serial = attrs.get(
            "serial_number",
            device.serial_number
            if device
            else "",
        )

        location = attrs.get(
            "location",
            device.location
            if device
            else "",
        ).strip()

        external = attrs.get(
            "external_device_name",
            device.external_device_name
            if device
            else "",
        ).strip()

        password = (
            attrs.pop("password", None)
            or None
        )

        # Default protocol-specific fields.

        soap_url = ""
        soap_username = ""

        isapi_username = ""
        isapi_scheme = "https"

        # =========================================
        # TCP CONFIGURATION
        # =========================================

        if kind == "TCP":

            ip = attrs.get(
                "ip_address",
                connection.ip_address
                if same
                else None,
            )

            port = attrs.get(
                "port",
                connection.port
                if same
                else 4370,
            )

            external = ""

            if not ip:

                raise serializers.ValidationError({
                    "ip_address": (
                        "IP address is required."
                    )
                })

            if password is not None and (
                not password.isascii()
                or not password.isdigit()
                or len(password) > 10
                or int(password) > 4294967295
            ):

                raise serializers.ValidationError({
                    "password": (
                        "Invalid numeric communication "
                        "password."
                    )
                })

            changed = (
                not same
                or (ip, port) != (
                    connection.ip_address,
                    connection.port,
                )
            )

            duplicate = BiometricDevice.objects.filter(
                tenant_id=user.tenant_id,
                connection__connection_type="TCP",
                connection__ip_address=ip,
                connection__port=port,
            )

            validate_connection_destination(
                tenant_id=user.tenant_id,
                connection_type=kind,
                ip_value=ip,
                port=port,
            )

        # =========================================
        # SOAP CONFIGURATION
        # =========================================

        elif kind == "SOAP":

            ip = None

            port = 4370

            soap_url = attrs.get(
                "soap_url",
                connection.soap_url
                if same
                else "",
            ).strip()

            soap_username = attrs.get(
                "soap_username",
                connection.soap_username
                if same
                else "",
            ).strip()

            if not all([
                soap_url,
                soap_username,
                location,
                external,
            ]):

                raise serializers.ValidationError({
                    "connection": (
                        "SOAP URL, username, location "
                        "and external device name "
                        "are required."
                    )
                })

            changed = (
                not same
                or (
                    soap_url,
                    soap_username,
                ) != (
                    connection.soap_url,
                    connection.soap_username,
                )
            )

            duplicate = BiometricDevice.objects.filter(
                tenant_id=user.tenant_id,
                connection__connection_type="SOAP",
                connection__soap_url=soap_url,
                location__iexact=location,
                external_device_name__iexact=external,
            )

            validate_connection_destination(
                tenant_id=user.tenant_id,
                connection_type=kind,
                soap_url=soap_url,
            )

        # =========================================
        # HIKVISION ISAPI CONFIGURATION
        # =========================================

        elif kind == "ISAPI":

            ip = attrs.get(
                "ip_address",
                connection.ip_address
                if same
                else None,
            )

            isapi_scheme = attrs.get(
                "isapi_scheme",
                connection.isapi_scheme
                if same
                else "https",
            )

            isapi_username = attrs.get(
                "isapi_username",
                connection.isapi_username
                if same
                else "",
            ).strip()

            default_port = (
                443
                if isapi_scheme == "https"
                else 80
            )

            port = attrs.get(
                "port",
                connection.port
                if (
                    same
                    and isapi_scheme
                    == connection.isapi_scheme
                )
                else default_port,
            )

            external = ""

            if not ip:

                raise serializers.ValidationError({
                    "ip_address": (
                        "IP address is required."
                    )
                })

            if not isapi_username:

                raise serializers.ValidationError({
                    "isapi_username": (
                        "Hikvision username is required."
                    )
                })

            changed = (
                not same
                or (
                    ip,
                    port,
                    isapi_username,
                    isapi_scheme,
                ) != (
                    connection.ip_address,
                    connection.port,
                    connection.isapi_username,
                    connection.isapi_scheme,
                )
            )

            duplicate = BiometricDevice.objects.filter(
                tenant_id=user.tenant_id,
                connection__connection_type="ISAPI",
                connection__ip_address=ip,
                connection__port=port,
            )

            validate_connection_destination(
                tenant_id=user.tenant_id,
                connection_type=kind,
                ip_value=ip,
                port=port,
                isapi_scheme=isapi_scheme,
            )

        # =========================================
        # DUPLICATE DEVICE VALIDATION
        # =========================================

        if device:

            duplicate = duplicate.exclude(
                pk=device.pk
            )

            if duplicate.exists():

                raise serializers.ValidationError({
                    "connection": (
                        "A device with this connection endpoint "
                        "is already registered."
                    )
                })

        # =========================================
        # SHARED SOAP SERVER PROTECTION
        # =========================================

        if (
            kind == "SOAP"
            and user.role == "BRANCH_ADMIN"
            and changed
            and BiometricDevice.objects.filter(
                tenant_id=user.tenant_id,
                connection__connection_type="SOAP",
                connection__soap_url=soap_url,
            ).exclude(
                branch_id=user.branch_id
            ).exists()
        ):

            raise serializers.ValidationError({
                "soap_url": (
                    "A tenant administrator must "
                    "configure shared SOAP servers."
                )
            })

        # =========================================
        # PASSWORD VALIDATION
        # =========================================

        if changed and password is None:

            raise serializers.ValidationError({
                "password": (
                    "Enter credentials for "
                    "the new connection."
                )
            })

        # =========================================
        # HISTORICAL ATTENDANCE PROTECTION
        # =========================================

        if (
            device
            and branch.pk != device.branch_id
            and device.attendance_records.filter(
                branch__isnull=True
            ).exists()
        ):

            raise serializers.ValidationError({
                "branch": (
                    "Resolve historical attendance "
                    "branch before transfer."
                )
            })

        # =========================================
        # DEVICE IDENTITY VALIDATION
        # =========================================

        identity = bool(
            device
            and (
                changed
                or serial != device.serial_number
                or branch.pk != device.branch_id
                or (
                    kind == "SOAP"
                    and (
                        location != device.location
                        or external
                        != device.external_device_name
                    )
                )
            )
        )

        # Endpoint/credential changes on a serial-verified physical device
        # are not a new history ownership period. SOAP identity is less
        # certain, so changes to its source keep the boundary conservative.
        ownership_changed = bool(device and (
            serial.casefold() != device.serial_number.casefold()
            or branch.pk != device.branch_id
            or kind != device.connection_type
            or (kind == "SOAP" and (changed or identity))
        ))

        # A changed identity receives an independent
        # employee mapping namespace.

        new_directory = changed or identity

        if (
            new_directory
            and not changed
            and password is None
        ):

            if not connection_in_branch(
                connection,
                user,
            ):

                raise serializers.ValidationError({
                    "password": (
                        "Enter credentials for "
                        "the revised device."
                    )
                })

            password = get_connection_password(
                connection
            )

        if (
            password is not None
            and not new_directory
            and not connection_in_branch(
                connection,
                user,
            )
        ):

            raise serializers.ValidationError({
                "password": (
                    "Shared connection credentials "
                    "require tenant administrator access."
                )
            })

        # =========================================
        # REMOVE CONNECTION-ONLY FIELDS
        # =========================================

        attrs.pop("soap_url", None)

        attrs.pop("soap_username", None)

        attrs.pop("isapi_username", None)

        attrs.pop("isapi_scheme", None)

        # =========================================
        # DEVICE MODEL FIELDS
        # =========================================

        attrs.update(
            branch=branch,
            connection_type=kind,
            ip_address=ip,
            port=port,
            location=location,
            external_device_name=external,
            time_zone=self.validate_time_zone(
                attrs.get(
                    "time_zone",
                    device.time_zone
                    if device
                    else "330",
                )
            ),
        )

        # Store connection-specific configuration
        # separately from BiometricDevice fields.

        self._config = {
            "new_directory": new_directory,
            "password": password,
            "soap_url": soap_url,
            "soap_username": soap_username,
            "isapi_username": isapi_username,
            "isapi_scheme": isapi_scheme,
            "identity": identity,
            "ownership_changed": ownership_changed,
        }

        return attrs

    # =============================================
    # RESOLVE BIOMETRIC CONNECTION
    # =============================================

    def resolve_connection(
        self,
        data,
        old=None,
    ):

        config = self._config

        new_directory = config["new_directory"]

        password = config["password"]

        soap_url = config["soap_url"]

        soap_username = config["soap_username"]

        isapi_username = config["isapi_username"]

        isapi_scheme = config["isapi_scheme"]

        identity = config["identity"]

        user = self.context["request"].user

        kind = data["connection_type"]

        # -----------------------------------------
        # EXISTING CONNECTION
        # -----------------------------------------

        if not new_directory:

            if password is not None:

                old.encrypted_password = (
                    encrypt_password(password)
                )

                old.credential_key = ""

                old.save(
                    update_fields=[
                        "encrypted_password",
                        "credential_key",
                        "updated_at",
                    ]
                )

                old.devices.update(
                    is_verified=False,
                    verified_at=None,
                )

            return old

        # -----------------------------------------
        # REUSE AUTHORIZED SOAP DIRECTORY
        # -----------------------------------------

        if kind == "SOAP" and not identity:

            candidates = (
                BiometricConnection.objects.filter(
                    tenant_id=user.tenant_id,
                    connection_type="SOAP",
                    soap_url=soap_url,
                    soap_username=soap_username,
                    is_active=True,
                )
            )

            for candidate in candidates:

                if (
                    connection_in_branch(
                        candidate,
                        user,
                    )
                    and get_connection_password(
                        candidate
                    ) == password
                ):

                    return candidate

        # -----------------------------------------
        # CREATE NEW CONNECTION
        # -----------------------------------------

        return BiometricConnection.objects.create(

            tenant_id=user.tenant_id,

            name=f"{kind} - {uuid4().hex}",

            connection_type=kind,

            # SOAP

            soap_url=soap_url,

            soap_username=soap_username,

            # ISAPI

            isapi_username=isapi_username,

            isapi_scheme=isapi_scheme,

            # COMMON

            ip_address=data["ip_address"],

            port=data["port"],

            encrypted_password=encrypt_password(
                password
            ),

            credential_key="",

            is_active=True,
        )

    # =============================================
    # CREATE DEVICE
    # =============================================

    @transaction.atomic
    def create(self, validated_data):

        validated_data["tenant_id"] = (
            self.context["request"].user.tenant_id
        )

        validated_data["connection"] = (
            self.resolve_connection(validated_data)
        )

        # Older punches require explicit history authorization during sync.
        validated_data["configuration_started_at"] = timezone.now()

        return super().create(validated_data)

    # =============================================
    # UPDATE DEVICE
    # =============================================

    @transaction.atomic
    def update(
        self,
        instance,
        validated_data,
    ):

        config = self._config

        new_directory = config["new_directory"]

        password = config["password"]

        identity = config["identity"]

        user = self.context["request"].user
        old_connection = instance.connection
        can_cleanup_old = bool(old_connection and connection_in_branch(old_connection, user))
        connection = self.resolve_connection(validated_data, old_connection)

        validated_data["connection"] = connection

        timezone_changed = (
            validated_data["time_zone"]
            != instance.time_zone
        )

        active_status_changed = (
            validated_data.get(
                "is_active",
                instance.is_active,
            )
            != instance.is_active
        )

        # -----------------------------------------
        # REQUIRE REVERIFICATION
        # -----------------------------------------

        if (
            new_directory
            or password is not None
            or timezone_changed
            or active_status_changed
        ):

            validated_data.update(
                is_verified=False,
                verified_at=None,
            )

        # -----------------------------------------
        # CONFIGURATION VERSION
        # -----------------------------------------

        if identity or timezone_changed:

            validated_data[
                "configuration_version"
            ] = (
                instance.configuration_version + 1
            )

        if config["ownership_changed"]:
            validated_data["configuration_started_at"] = timezone.now()

        updated = super().update(instance, validated_data)
        if can_cleanup_old and old_connection.pk != connection.pk:
            cleanup_unused_connection(old_connection.pk, user, authorized=True)
        return updated


# =================================================
# BIOMETRIC EMPLOYEE MAPPING SERIALIZER
# =================================================

class BiometricEmployeeMappingSerializer(
    serializers.ModelSerializer
):

    member_name = serializers.CharField(
        source="member.name",
        read_only=True,
        default=None,
    )

    staff_name = serializers.CharField(
        source="staff.name",
        read_only=True,
        default=None,
    )

    connection_name = serializers.CharField(
        source="connection.name",
        read_only=True,
        default=None,
    )

    class Meta:

        model = BiometricEmployeeMapping

        fields = [
            "id",
            "connection",
            "connection_name",
            "essl_employee_code",
            "essl_employee_name",
            "member",
            "member_name",
            "staff",
            "staff_name",
            "is_active",
            "last_synced_at",
        ]

        read_only_fields = fields