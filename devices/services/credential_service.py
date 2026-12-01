import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


# =================================================
# GET ENCRYPTION CIPHER
# =================================================

def get_cipher():

    key = getattr(
        settings,
        "BIOMETRIC_ENCRYPTION_KEY",
        ""
    )

    if not key:

        raise RuntimeError(
            "Biometric encryption key is not configured."
        )

    if isinstance(key, str):

        key = key.encode()

    return Fernet(key)


# =================================================
# ENCRYPT PASSWORD
# =================================================

def encrypt_password(password):

    return get_cipher().encrypt(
        str(password).encode()
    ).decode()


# =================================================
# GET CONNECTION PASSWORD
# =================================================

def get_connection_password(connection):

    if not connection.tenant_id:

        raise RuntimeError(
            "Connection tenant is missing."
        )

    encrypted_password = getattr(
        connection,
        "encrypted_password",
        ""
    )

    if encrypted_password:

        try:

            return get_cipher().decrypt(
                encrypted_password.encode()
            ).decode()

        except InvalidToken:

            raise RuntimeError(
                "Unable to decrypt connection password."
            ) from None

    # =================================================
    # EXISTING ENVIRONMENT-BASED CREDENTIALS
    # =================================================

    key = connection.credential_key

    if not key:

        raise RuntimeError(
            "Credentials are not configured."
        )

    prefix = f"BIOMETRIC_T{connection.tenant_id}_"

    if not key.startswith(prefix):

        raise RuntimeError(
            "Invalid credential reference."
        )

    password = os.environ.get(key)

    if password is None:

        raise RuntimeError(
            "Connection password is unavailable."
        )

    return password