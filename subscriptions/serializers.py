from rest_framework import serializers

from .models import Subscription
from .services import get_subscription_status


class SubscriptionSerializer(serializers.ModelSerializer):

    tenant_name = serializers.CharField(
        source="tenant.name",
        read_only=True
    )

    status = serializers.SerializerMethodField()

    has_access = serializers.BooleanField(
        read_only=True
    )

    days_remaining = serializers.IntegerField(
        read_only=True
    )

    class Meta:
        model = Subscription

        fields = [
            "id",
            "tenant_name",
            "status",
            "trial_started_at",
            "trial_ends_at",
            "subscription_started_at",
            "subscription_ends_at",
            "has_access",
            "days_remaining",
        ]

        read_only_fields = fields

    def get_status(self, obj):

        return get_subscription_status(obj)