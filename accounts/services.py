# from uuid import uuid4

# from django.contrib.auth import get_user_model
# from django.db import transaction
# from django.utils.text import slugify
# from django.core.exceptions import ValidationError

# from subscriptions.services import activate_free_trial

# from .email_service import validate_verification_token
# from adminapp.models import Tenant, Branch


# User = get_user_model()


# # =================================================
# # GENERATE UNIQUE TENANT SLUG
# # =================================================

# def generate_tenant_slug(gym_name):

#     base_slug = slugify(gym_name)[:35] or "gym"

#     return f"{base_slug}-{uuid4().hex[:12]}"


# # =================================================
# # REGISTER NEW GYM
# # =================================================

# @transaction.atomic
# def register_gym(validated_data):

#     gym_name = validated_data["gym_name"]
#     owner_name = validated_data["owner_name"]
#     email = validated_data["email"]
#     phone = validated_data["phone"]
#     location = validated_data["location"]
#     password = validated_data["password"]

#     # =================================================
#     # CREATE TENANT
#     # =================================================

#     tenant = Tenant.objects.create(
#         name=gym_name,
#         slug=generate_tenant_slug(gym_name),
#         email=email,
#         phone=phone,
#         is_active=True
#         # is_active=False
#     )

#     # =================================================
#     # CREATE DEFAULT BRANCH
#     # =================================================

#     Branch.objects.create(
#         tenant=tenant,
#         name="Main Branch",
#         location=location,
#         manager_name=owner_name,
#         phone=phone,
#         is_active=True
#     )

#     # =================================================
#     # CREATE TENANT ADMIN
#     # =================================================

#     user = User.objects.create_user(
#         username=email,
#         email=email,
#         password=password,
#         first_name=owner_name,
#         tenant=tenant,
#         branch=None,
#         role="TENANT_ADMIN",
#         is_active=False,
#         is_staff=False,
#         is_superuser=False
#     )

#     activate_free_trial(tenant)

#     return user


# # =================================================
# # VERIFY EMAIL AND ACTIVATE TRIAL
# # =================================================

# @transaction.atomic
# def verify_gym_account(token):

#     data = validate_verification_token(token)

#     user = User.objects.select_for_update().get(
#         pk=data["user_id"],
#         email=data["email"]
#     )

#     if user.role != "TENANT_ADMIN":

#         raise ValidationError(
#             "Invalid verification account."
#         )

#     if not user.tenant_id:

#         raise ValidationError(
#             "Tenant not found."
#         )

#     if user.is_active:

#         raise ValidationError(
#             "Account is already verified."
#         )

#     tenant = Tenant.objects.select_for_update().get(
#         pk=user.tenant_id
#     )

#     if tenant.is_active or hasattr(
#         tenant, "subscription"
#     ):

#         raise ValidationError(
#             "Account cannot be activated."
#         )

#     # Activate tenant

#     tenant.is_active = True

#     tenant.save(
#         update_fields=["is_active"]
#     )

#     # Activate user

#     user.is_active = True

#     user.save(
#         update_fields=["is_active"]
#     )

#     # Activate seven-day trial

#     subscription = activate_free_trial(tenant)

#     return user, subscription





from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.text import slugify
from django.core.exceptions import ValidationError

from subscriptions.services import activate_free_trial

from .email_service import validate_verification_token
from adminapp.models import Tenant, Branch


User = get_user_model()


# =================================================
# GENERATE UNIQUE TENANT SLUG
# =================================================

def generate_tenant_slug(gym_name):

    base_slug = slugify(gym_name)[:35] or "gym"

    return f"{base_slug}-{uuid4().hex[:12]}"


# =================================================
# REGISTER NEW GYM
# =================================================

@transaction.atomic
def register_gym(validated_data):

    gym_name = validated_data["gym_name"]
    owner_name = validated_data["owner_name"]
    email = validated_data["email"]
    phone = validated_data["phone"]
    location = validated_data["location"]
    password = validated_data["password"]

    # =================================================
    # CREATE TENANT
    # =================================================

    tenant = Tenant.objects.create(
        name=gym_name,
        slug=generate_tenant_slug(gym_name),
        email=email,
        phone=phone,

        # Email verification temporarily disabled
        # is_active=False,
        is_active=True
    )

    # =================================================
    # CREATE DEFAULT BRANCH
    # =================================================

    Branch.objects.create(
        tenant=tenant,
        name="Main Branch",
        location=location,
        manager_name=owner_name,
        phone=phone,
        is_active=True
    )

    # =================================================
    # CREATE TENANT ADMIN
    # =================================================

    user = User.objects.create_user(
        username=email,
        email=email,
        password=password,
        first_name=owner_name,
        tenant=tenant,
        branch=None,
        role="TENANT_ADMIN",

        # Email verification temporarily disabled
        # is_active=False,
        is_active=True,

        is_staff=False,
        is_superuser=False
    )

    # Activate trial directly without email verification
    activate_free_trial(tenant)

    return user


# =================================================
# VERIFY EMAIL AND ACTIVATE TRIAL
# PRESERVED FOR FUTURE USE
# =================================================

@transaction.atomic
def verify_gym_account(token):

    data = validate_verification_token(token)

    user = User.objects.select_for_update().get(
        pk=data["user_id"],
        email=data["email"]
    )

    if user.role != "TENANT_ADMIN":

        raise ValidationError(
            "Invalid verification account."
        )

    if not user.tenant_id:

        raise ValidationError(
            "Tenant not found."
        )

    if user.is_active:

        raise ValidationError(
            "Account is already verified."
        )

    tenant = Tenant.objects.select_for_update().get(
        pk=user.tenant_id
    )

    if tenant.is_active or hasattr(
        tenant, "subscription"
    ):

        raise ValidationError(
            "Account cannot be activated."
        )

    # Activate tenant

    tenant.is_active = True

    tenant.save(
        update_fields=["is_active"]
    )

    # Activate user

    user.is_active = True

    user.save(
        update_fields=["is_active"]
    )

    # Activate seven-day trial

    subscription = activate_free_trial(tenant)

    return user, subscription