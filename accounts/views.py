# import logging

# from django.conf import settings
# from django.core import signing
# from django.core.exceptions import ValidationError
# from django.contrib.auth import get_user_model
# from django.db import IntegrityError

# from rest_framework.decorators import (
#     api_view,
#     permission_classes,
#     authentication_classes,
#     throttle_classes,
# )

# from rest_framework.permissions import AllowAny
# from rest_framework.throttling import AnonRateThrottle
# from rest_framework.response import Response
# from rest_framework import status

# from .serializers import SignupSerializer

# from .services import (
#     register_gym,
#     verify_gym_account,
# )

# from .email_service import send_verification_email


# logger = logging.getLogger(__name__)

# User = get_user_model()


# class SignupThrottle(AnonRateThrottle):

#     scope = "public_signup"


# class VerificationThrottle(AnonRateThrottle):

#     scope = "public_verification"


# # =================================================
# # PUBLIC SIGNUP
# # =================================================

# @api_view(["POST"])
# @authentication_classes([])
# @permission_classes([AllowAny])
# @throttle_classes([SignupThrottle])
# def signup(request):

#     if not settings.PUBLIC_TRIAL_ENABLED:

#         return Response(
#             {"error": "Registration is unavailable."},
#             status=status.HTTP_403_FORBIDDEN
#         )

#     serializer = SignupSerializer(
#         data=request.data
#     )

#     if not serializer.is_valid():

#         return Response(
#             serializer.errors,
#             status=status.HTTP_400_BAD_REQUEST
#         )

#     try:

#         user = register_gym(
#             serializer.validated_data
#         )

#     except IntegrityError:

#         return Response(
#             {
#                 "error":
#                     "Unable to register this account."
#             },
#             status=status.HTTP_409_CONFLICT
#         )

#     try:

#         send_verification_email(user)

#     except Exception:

#         logger.exception(
#             "Registration email delivery failed."
#         )

#         return Response(
#             {
#                 "message": (
#                     "Account created, but verification "
#                     "email could not be sent."
#                 ),
#                 "email": user.email,
#                 "verification_required": True,
#                 "email_sent": False
#             },
#             status=status.HTTP_201_CREATED
#         )

#     return Response(
#         {
#             "message": (
#                 "Registration successful. "
#                 "Please verify your email."
#             ),
#             "email": user.email,
#             "verification_required": True,
#             "email_sent": True
#         },
#         status=status.HTTP_201_CREATED
#     )


# # =================================================
# # VERIFY EMAIL
# # =================================================

# @api_view(["POST"])
# @authentication_classes([])
# @permission_classes([AllowAny])
# @throttle_classes([VerificationThrottle])
# def verify_email(request):

#     token = request.data.get("token")

#     if not isinstance(token, str) or not token:

#         return Response(
#             {"error": "Verification token is required."},
#             status=status.HTTP_400_BAD_REQUEST
#         )

#     try:

#         user, subscription = verify_gym_account(token)

#     except signing.SignatureExpired:

#         return Response(
#             {"error": "Verification link has expired."},
#             status=status.HTTP_400_BAD_REQUEST
#         )

#     except (
#         signing.BadSignature,
#         User.DoesNotExist,
#         KeyError,
#         TypeError,
#         ValueError,
#     ):

#         return Response(
#             {"error": "Invalid verification link."},
#             status=status.HTTP_400_BAD_REQUEST
#         )

#     except ValidationError as exc:

#         return Response(
#             {"error": exc.messages[0]},
#             status=status.HTTP_400_BAD_REQUEST
#         )

#     return Response(
#         {
#             "message": (
#                 "Email verified successfully. "
#                 "Your 7-day free trial has started."
#             ),
#             "email": user.email,
#             "gym_name": user.tenant.name,
#             "subscription_status": subscription.status,
#             "trial_started_at": subscription.trial_started_at,
#             "trial_ends_at": subscription.trial_ends_at,
#             "days_remaining": subscription.days_remaining,
#         },
#         status=status.HTTP_200_OK
#     )


import logging

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from rest_framework.decorators import (
    api_view,
    permission_classes,
    authentication_classes,
    throttle_classes,
)

from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle
from rest_framework.response import Response
from rest_framework import status

from .serializers import SignupSerializer

from .services import (
    register_gym,
    verify_gym_account,
)

# Temporarily disabled email sending
# from .email_service import send_verification_email


logger = logging.getLogger(__name__)

User = get_user_model()


class SignupThrottle(AnonRateThrottle):

    scope = "public_signup"


class VerificationThrottle(AnonRateThrottle):

    scope = "public_verification"


# =================================================
# PUBLIC SIGNUP
# =================================================

@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([SignupThrottle])
def signup(request):

    if not settings.PUBLIC_TRIAL_ENABLED:

        return Response(
            {"error": "Registration is unavailable."},
            status=status.HTTP_403_FORBIDDEN
        )

    serializer = SignupSerializer(
        data=request.data
    )

    if not serializer.is_valid():

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )

    try:

        user = register_gym(
            serializer.validated_data
        )

    except IntegrityError:

        return Response(
            {
                "error":
                    "Unable to register this account."
            },
            status=status.HTTP_409_CONFLICT
        )

    # =================================================
    # EMAIL VERIFICATION - TEMPORARILY DISABLED
    # =================================================

    # try:
    #
    #     send_verification_email(user)
    #
    # except Exception:
    #
    #     logger.exception(
    #         "Registration email delivery failed."
    #     )
    #
    #     return Response(
    #         {
    #             "message": (
    #                 "Account created, but verification "
    #                 "email could not be sent."
    #             ),
    #             "email": user.email,
    #             "verification_required": True,
    #             "email_sent": False
    #         },
    #         status=status.HTTP_201_CREATED
    #     )
    #
    # return Response(
    #     {
    #         "message": (
    #             "Registration successful. "
    #             "Please verify your email."
    #         ),
    #         "email": user.email,
    #         "verification_required": True,
    #         "email_sent": True
    #     },
    #     status=status.HTTP_201_CREATED
    # )

    # =================================================
    # DIRECT REGISTRATION WITHOUT EMAIL VERIFICATION
    # =================================================

    return Response(
        {
            "message": (
                "Registration successful. "
                "Your 7-day free trial has started."
            ),
            "email": user.email,
            "verification_required": False,
            "email_sent": False,
        },
        status=status.HTTP_201_CREATED
    )


# =================================================
# VERIFY EMAIL - TEMPORARILY DISABLED
# =================================================

@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([VerificationThrottle])
def verify_email(request):

    return Response(
        {"error": "Email verification is temporarily disabled."},
        status=status.HTTP_403_FORBIDDEN
    )

    # token = request.data.get("token")
    #
    # if not isinstance(token, str) or not token:
    #
    #     return Response(
    #         {"error": "Verification token is required."},
    #         status=status.HTTP_400_BAD_REQUEST
    #     )
    #
    # try:
    #
    #     user, subscription = verify_gym_account(token)
    #
    # except signing.SignatureExpired:
    #
    #     return Response(
    #         {"error": "Verification link has expired."},
    #         status=status.HTTP_400_BAD_REQUEST
    #     )
    #
    # except (
    #     signing.BadSignature,
    #     User.DoesNotExist,
    #     KeyError,
    #     TypeError,
    #     ValueError,
    # ):
    #
    #     return Response(
    #         {"error": "Invalid verification link."},
    #         status=status.HTTP_400_BAD_REQUEST
    #     )
    #
    # except ValidationError as exc:
    #
    #     return Response(
    #         {"error": exc.messages[0]},
    #         status=status.HTTP_400_BAD_REQUEST
    #     )
    #
    # return Response(
    #     {
    #         "message": (
    #             "Email verified successfully. "
    #             "Your 7-day free trial has started."
    #         ),
    #         "email": user.email,
    #         "gym_name": user.tenant.name,
    #         "subscription_status": subscription.status,
    #         "trial_started_at": subscription.trial_started_at,
    #         "trial_ends_at": subscription.trial_ends_at,
    #         "days_remaining": subscription.days_remaining,
    #     },
    #     status=status.HTTP_200_OK
    # )