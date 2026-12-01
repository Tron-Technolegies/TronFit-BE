from rest_framework_simplejwt.authentication import (
    JWTAuthentication,
)

from rest_framework.exceptions import PermissionDenied

from .models import Subscription


class SubscriptionJWTAuthentication(JWTAuthentication):

    SUBSCRIPTION_EXEMPT_VIEWS = {
        "subscription_status",
    }

    # =================================================
    # SUPER ADMIN ALLOWED VIEWS
    # =================================================

    SUPERADMIN_ALLOWED_VIEWS = {
        "superadmin_dashboard",
        "superadmin_companies",
        "superadmin_company_details",
        "superadmin_extend_trial",
        "superadmin_cancel_trial",
        "superadmin_reactivate_trial",
        "superadmin_deactivate_company",
        "superadmin_activate_company",
        "superadmin_delete_company",
        "superadmin_users",
    }

    def authenticate(self, request):

        # =================================================
        # EXISTING JWT AUTHENTICATION
        # =================================================

        result = super().authenticate(request)

        if result is None:
            return None

        user, validated_token = result

        # =================================================
        # GET CURRENT URL NAME
        # =================================================

        resolver_match = getattr(
            request,
            "resolver_match",
            None
        )

        url_name = (
            resolver_match.url_name
            if resolver_match
            else None
        )

        # =================================================
        # VALIDATE USER ACCOUNT
        # =================================================

        if not user.is_active:

            raise PermissionDenied({
                "error": "Your account is inactive.",
                "code": "user_inactive",
            })

        # =================================================
        # PLATFORM SUPER ADMIN
        # =================================================

        if user.is_superuser:

            # Super Admin must not belong to a tenant
            # or branch.

            if (
                user.tenant_id is not None
                or user.branch_id is not None
            ):

                raise PermissionDenied({
                    "error": (
                        "Invalid Super Admin configuration."
                    ),
                    "code": "invalid_superadmin",
                })

            # Allow only platform management APIs.

            if url_name in self.SUPERADMIN_ALLOWED_VIEWS:

                return user, validated_token

            raise PermissionDenied({
                "error": (
                    "This API is not available "
                    "for platform administrators."
                ),
                "code": "superadmin_access_denied",
            })

        # =================================================
        # BLOCK NORMAL USERS FROM SUPER ADMIN APIs
        # =================================================

        if url_name in self.SUPERADMIN_ALLOWED_VIEWS:

            raise PermissionDenied({
                "error": "Super Admin access required.",
                "code": "superadmin_required",
            })

        # =================================================
        # VALIDATE TENANT
        # =================================================

        tenant = getattr(user, "tenant", None)

        if not tenant:

            raise PermissionDenied({
                "error": "Tenant not found.",
                "code": "tenant_not_found",
            })

        if not tenant.is_active:

            raise PermissionDenied({
                "error": "Your gym account is inactive.",
                "code": "tenant_inactive",
            })

        # =================================================
        # EXEMPT SUBSCRIPTION STATUS API
        # =================================================

        if url_name in self.SUBSCRIPTION_EXEMPT_VIEWS:

            return user, validated_token

        # =================================================
        # CHECK SUBSCRIPTION
        # =================================================

        subscription = Subscription.objects.filter(
            tenant_id=tenant.id
        ).first()

        if not subscription:

            raise PermissionDenied({
                "error": "No subscription found.",
                "code": "subscription_not_found",
            })

        if not subscription.has_access:

            raise PermissionDenied({
                "error": (
                    "Your TronFit subscription "
                    "has expired or is inactive."
                ),
                "code": "subscription_inactive",
            })

        return user, validated_token