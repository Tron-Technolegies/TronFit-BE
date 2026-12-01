from rest_framework.permissions import BasePermission

from .models import Subscription


class HasActiveSubscription(BasePermission):

    message = "Your TronFit subscription has expired."

    code = "subscription_expired"

    def has_permission(self, request, view):

        user = request.user

        if not user.is_authenticated:
            return False

        tenant = getattr(user, "tenant", None)

        if not tenant:
            self.message = "Tenant not found."
            return False

        if not tenant.is_active:
            self.message = "Your gym account is inactive."
            return False

        subscription = Subscription.objects.filter(
            tenant=tenant
        ).first()

        if not subscription:
            self.message = "No active subscription found."
            return False

        if not subscription.has_access:
            self.message = (
                "Your TronFit subscription has expired."
            )
            return False

        return True