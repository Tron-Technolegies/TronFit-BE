from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail


VERIFICATION_SALT = "tronfit-email-verification"

VERIFICATION_MAX_AGE = 60 * 60 * 24


# =================================================
# GENERATE VERIFICATION TOKEN
# =================================================

def generate_verification_token(user):

    return signing.dumps(
        {
            "user_id": user.pk,
            "email": user.email,
        },
        salt=VERIFICATION_SALT
    )


# =================================================
# VALIDATE VERIFICATION TOKEN
# =================================================

def validate_verification_token(token):

    return signing.loads(
        token,
        salt=VERIFICATION_SALT,
        max_age=VERIFICATION_MAX_AGE
    )


# =================================================
# SEND VERIFICATION EMAIL
# =================================================

def send_verification_email(user):

    token = generate_verification_token(user)

    query = urlencode({
        "token": token
    })

    verification_url = (
        f"{settings.TRIAL_FRONTEND_URL.rstrip('/')}"
        f"/verify-email?{query}"
    )

    subject = "Verify your TronFit account"

    message = (
        f"Hi {user.first_name},\n\n"
        "Welcome to TronFit!\n\n"
        "Verify your email to activate your "
        "7-day free trial.\n\n"
        f"{verification_url}\n\n"
        "This link expires in 24 hours.\n\n"
        "If you did not register, ignore this email.\n\n"
        "TronFit Team"
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False
    )