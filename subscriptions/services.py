from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from adminapp.models import Tenant
from .models import Subscription


TRIAL_DURATION_DAYS = 7


# =================================================
# ACTIVATE FREE TRIAL
# =================================================

@transaction.atomic
def activate_free_trial(tenant):

    tenant = Tenant.objects.select_for_update().get(
        pk=tenant.pk
    )

    if not tenant.is_active:
        raise ValidationError("Tenant is inactive.")

    now = timezone.now()

    subscription, created = Subscription.objects.get_or_create(
        tenant=tenant,
        defaults={
            "status": "TRIAL",
            "trial_started_at": now,
            "trial_ends_at": now + timedelta(
                days=TRIAL_DURATION_DAYS
            ),
        }
    )

    if not created:
        raise ValidationError(
            "This tenant already has a subscription."
        )

    return subscription


# =================================================
# GET SUBSCRIPTION
# =================================================

def get_subscription(tenant):

    return Subscription.objects.filter(
        tenant=tenant
    ).first()


# =================================================
# GET EFFECTIVE SUBSCRIPTION STATUS
# =================================================

def get_subscription_status(subscription):

    if not subscription:
        return "NO_SUBSCRIPTION"

    if subscription.status in ["TRIAL", "ACTIVE"]:

        if not subscription.has_access:
            return "EXPIRED"

    return subscription.status


# =================================================
# VALIDATE TRIAL
# =================================================

def validate_trial_subscription(subscription):

    if (
        not subscription.trial_started_at
        or not subscription.trial_ends_at
    ):
        raise ValidationError(
            "This company does not have a valid trial."
        )

    if (
        subscription.status in ["ACTIVE", "LEGACY"]
        or subscription.subscription_started_at
        or subscription.subscription_ends_at
    ):
        raise ValidationError(
            "This company is not a trial customer."
        )


# =================================================
# GET TRIAL EXTENSION DETAILS
# =================================================

def get_trial_extension_details(subscription):

    if (
        not subscription
        or not subscription.trial_started_at
        or not subscription.trial_ends_at
    ):

        return {
            "is_extended": False,
            "extended_days": 0,
            "original_trial_ends_at": None,
            "total_trial_days": 0,
        }

    original_expiry = (
        subscription.trial_started_at
        + timedelta(days=TRIAL_DURATION_DAYS)
    )

    extension = (
        subscription.trial_ends_at
        - original_expiry
    )

    total_duration = (
        subscription.trial_ends_at
        - subscription.trial_started_at
    )

    return {
        "is_extended": extension.total_seconds() > 0,

        "extended_days": max(
            0,
            extension.days + bool(
                extension.seconds
                or extension.microseconds
            )
        ),

        "original_trial_ends_at": original_expiry,

        "total_trial_days": max(
            0,
            total_duration.days + bool(
                total_duration.seconds
                or total_duration.microseconds
            )
        ),
    }


# =================================================
# GET SUPER ADMIN DISPLAY STATUS
# =================================================

def get_trial_display_status(subscription):

    if not subscription:
        return "NO_SUBSCRIPTION"

    if not subscription.tenant.is_active:
        return "INACTIVE"

    status = get_subscription_status(subscription)

    if status == "TRIAL":

        extension = get_trial_extension_details(
            subscription
        )

        if extension["is_extended"]:
            return "EXTENDED_TRIAL"

        return "ACTIVE_TRIAL"

    return status


# =================================================
# VALIDATE ADDITIONAL DAYS
# =================================================

def validate_extension_days(days):

    if (
        type(days) is not int
        or days < 1
        or days > 365
    ):

        raise ValidationError(
            "Trial days must be between 1 and 365."
        )


# =================================================
# EXTEND TRIAL
# =================================================

@transaction.atomic
def extend_trial(tenant, days):

    validate_extension_days(days)

    tenant = Tenant.objects.select_for_update().get(
        pk=tenant.pk
    )

    if not tenant.is_active:

        raise ValidationError(
            "Activate the company before extending its trial."
        )

    subscription = Subscription.objects.select_for_update().filter(
        tenant=tenant
    ).first()

    if not subscription:

        raise ValidationError(
            "Subscription not found."
        )

    validate_trial_subscription(subscription)

    if subscription.status not in [
        "TRIAL",
        "EXPIRED",
    ]:

        raise ValidationError(
            "This trial cannot be extended. "
            "Reactivate it first if cancelled."
        )

    now = timezone.now()

    # Active trial: extend from existing expiry.
    # Expired trial: extend from the current time.

    base_date = max(
        subscription.trial_ends_at,
        now,
    )

    subscription.trial_ends_at = (
        base_date + timedelta(days=days)
    )

    subscription.status = "TRIAL"

    subscription.save(
        update_fields=[
            "trial_ends_at",
            "status",
            "updated_at",
        ]
    )

    return subscription


# =================================================
# CANCEL TRIAL
# =================================================

@transaction.atomic
def cancel_trial(tenant):

    tenant = Tenant.objects.select_for_update().get(
        pk=tenant.pk
    )

    subscription = Subscription.objects.select_for_update().filter(
        tenant=tenant
    ).first()

    if not subscription:

        raise ValidationError(
            "Subscription not found."
        )

    validate_trial_subscription(subscription)

    if subscription.status not in [
        "TRIAL",
        "EXPIRED",
    ]:

        raise ValidationError(
            "This trial cannot be cancelled."
        )

    subscription.status = "CANCELLED"

    subscription.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    return subscription


# =================================================
# REACTIVATE CANCELLED TRIAL
# =================================================

@transaction.atomic
def reactivate_trial(tenant, days):

    validate_extension_days(days)

    tenant = Tenant.objects.select_for_update().get(
        pk=tenant.pk
    )

    if not tenant.is_active:

        raise ValidationError(
            "Activate the company first."
        )

    subscription = Subscription.objects.select_for_update().filter(
        tenant=tenant
    ).first()

    if not subscription:

        raise ValidationError(
            "Subscription not found."
        )

    validate_trial_subscription(subscription)

    if subscription.status != "CANCELLED":

        raise ValidationError(
            "Only cancelled trials can be reactivated."
        )

    now = timezone.now()

    subscription.status = "TRIAL"

    subscription.trial_ends_at = (
        max(
            now,
            subscription.trial_ends_at
        )
        + timedelta(days=days)
    )

    subscription.save(
        update_fields=[
            "status",
            "trial_ends_at",
            "updated_at",
        ]
    )

    return subscription


# =================================================
# DEACTIVATE COMPANY
# =================================================

@transaction.atomic
def deactivate_company(tenant):

    tenant = Tenant.objects.select_for_update().get(
        pk=tenant.pk
    )

    tenant.is_active = False

    tenant.save(
        update_fields=["is_active"]
    )

    return tenant


# =================================================
# ACTIVATE COMPANY
# =================================================

@transaction.atomic
def activate_company(tenant):

    tenant = Tenant.objects.select_for_update().get(
        pk=tenant.pk
    )

    tenant.is_active = True

    tenant.save(
        update_fields=["is_active"]
    )

    return tenant