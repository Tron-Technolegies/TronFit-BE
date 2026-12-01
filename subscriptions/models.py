from django.db import models
from django.utils import timezone

from adminapp.models import Tenant


class Subscription(models.Model):

    STATUS_CHOICES = [
        ("TRIAL", "Free Trial"),
        ("ACTIVE", "Active"),
        ("EXPIRED", "Expired"),
        ("SUSPENDED", "Suspended"),
        ("CANCELLED", "Cancelled"),
        ("LEGACY", "Existing Customer"),
    ]

    tenant = models.OneToOneField(
        Tenant,
        on_delete=models.CASCADE,
        related_name="subscription"
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="TRIAL"
    )

    trial_started_at = models.DateTimeField(
        null=True,
        blank=True
    )

    trial_ends_at = models.DateTimeField(
        null=True,
        blank=True
    )

    subscription_started_at = models.DateTimeField(
        null=True,
        blank=True
    )

    subscription_ends_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    @property
    def has_access(self):

        if not self.tenant.is_active:
            return False

        now = timezone.now()

        if self.status == "LEGACY":
            return True

        if self.status == "TRIAL":
            return bool(
                self.trial_started_at
                and self.trial_ends_at
                and self.trial_started_at <= now
                and now < self.trial_ends_at
            )

        if self.status == "ACTIVE":
            return bool(
                self.subscription_started_at
                and self.subscription_ends_at
                and self.subscription_started_at <= now
                and now < self.subscription_ends_at
            )

        return False

    @property
    def days_remaining(self):

        if not self.has_access:
            return 0

        if self.status == "TRIAL":
            end_date = self.trial_ends_at

        elif self.status == "ACTIVE":
            end_date = self.subscription_ends_at

        else:
            return 0

        remaining = end_date - timezone.now()

        return max(
            0,
            (remaining.days + bool(
                remaining.seconds
                or remaining.microseconds
            ))
        )

    def __str__(self):
        return f"{self.tenant.name} - {self.status}"