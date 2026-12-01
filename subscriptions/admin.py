from django.contrib import admin

from .models import Subscription


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):

    list_display = (
        "tenant",
        "status",
        "trial_started_at",
        "trial_ends_at",
        "days_remaining",
        "created_at",
    )

    list_filter = (
        "status",
        "created_at",
    )

    search_fields = (
        "tenant__name",
        "tenant__email",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )