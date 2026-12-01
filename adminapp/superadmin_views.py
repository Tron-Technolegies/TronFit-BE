import logging

from django.db import transaction, IntegrityError
from django.db.models import Count, Max
from django.db.models.deletion import ProtectedError, RestrictedError
from django.core.exceptions import ValidationError

from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from rest_framework.permissions import (
    IsAuthenticated,
    BasePermission,
)
from rest_framework.response import Response

from .models import (
    Tenant,
    CustomUser,
    Branch,
    Member,
)

from subscriptions.models import Subscription

from subscriptions.services import (
    get_subscription_status,
    get_trial_display_status,
    get_trial_extension_details,
    extend_trial,
    cancel_trial,
    reactivate_trial,
    deactivate_company,
    activate_company,
)


logger = logging.getLogger(__name__)


# =================================================
# SUPER ADMIN PERMISSION
# No separate permissions.py required
# =================================================

class IsSuperAdmin(BasePermission):

    message = "Super Admin access required."

    def has_permission(self, request, view):

        user = request.user

        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.is_superuser
            and user.tenant_id is None
            and user.branch_id is None
        )


# =================================================
# GET COMPANY SUBSCRIPTION
# =================================================

def get_company_subscription(tenant):

    try:
        return tenant.subscription

    except Subscription.DoesNotExist:
        return None


# =================================================
# COMPANY QUERYSET
# =================================================

def get_company_queryset():

    return Tenant.objects.select_related(
        "subscription"
    ).annotate(
        total_users=Count(
            "users",
            distinct=True,
        ),
        last_login=Max(
            "users__last_login"
        ),
    ).order_by("-created_at")


# =================================================
# PREPARE COMPANY RESPONSE
# =================================================

def prepare_company_data(tenant):

    subscription = get_company_subscription(
        tenant
    )

    extension = get_trial_extension_details(
        subscription
    )

    display_status = get_trial_display_status(
        subscription
    )

    has_access = bool(
        subscription
        and subscription.has_access
    )

    return {
        "id": tenant.id,

        "name": tenant.name,

        "slug": tenant.slug,

        "email": tenant.email,

        "phone": tenant.phone,

        "is_active": tenant.is_active,

        "created_at": tenant.created_at,

        "total_users": getattr(
            tenant,
            "total_users",
            0
        ),

        "last_login": getattr(
            tenant,
            "last_login",
            None
        ),

        "has_logged_in": bool(
            getattr(
                tenant,
                "last_login",
                None
            )
        ),

        "status": (
            subscription.status
            if subscription
            else "NO_SUBSCRIPTION"
        ),

        "effective_status": get_subscription_status(
            subscription
        ),

        "display_status": display_status,

        "has_access": has_access,

        "trial_started_at": (
            subscription.trial_started_at
            if subscription
            else None
        ),

        "trial_ends_at": (
            subscription.trial_ends_at
            if subscription
            else None
        ),

        "subscription_started_at": (
            subscription.subscription_started_at
            if subscription
            else None
        ),

        "subscription_ends_at": (
            subscription.subscription_ends_at
            if subscription
            else None
        ),

        "days_remaining": (
            subscription.days_remaining
            if subscription
            else 0
        ),

        **extension,
    }


# =================================================
# SUPER ADMIN DASHBOARD
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_dashboard(request):

    tenants = get_company_queryset()

    companies = [
        prepare_company_data(tenant)
        for tenant in tenants
    ]

    active_trials = [
        company
        for company in companies
        if company["status"] == "TRIAL"
        and company["has_access"]
    ]

    extended_trials = [
        company
        for company in active_trials
        if company["is_extended"]
    ]

    expired_trials = [
        company
        for company in companies
        if company["effective_status"] == "EXPIRED"
        and company["trial_started_at"]
        and not company["subscription_started_at"]
        and not company["subscription_ends_at"]
        and company["is_active"]
    ]

    cancelled_trials = [
        company
        for company in companies
        if company["status"] == "CANCELLED"
        and company["trial_started_at"]
        and not company["subscription_started_at"]
        and not company["subscription_ends_at"]
    ]

    expiring_soon = [
        company
        for company in active_trials
        if 0 < company["days_remaining"] <= 3
    ]

    logged_in_companies = [
        company
        for company in companies
        if company["has_logged_in"]
    ]

    return Response({

        "total_companies": len(companies),

        "active_companies": sum(
            company["has_access"]
            for company in companies
        ),

        "inactive_companies": sum(
            not company["has_access"]
            for company in companies
        ),

        "deactivated_companies": sum(
            not company["is_active"]
            for company in companies
        ),

        "active_trials": len(active_trials),

        "extended_trials": len(extended_trials),

        "inactive_trials": sum(
            not company["has_access"]
            for company in companies
            if company["trial_started_at"]
            and not company["subscription_started_at"]
            and not company["subscription_ends_at"]
        ),

        "expired_trials": len(expired_trials),

        "cancelled_trials": len(cancelled_trials),

        "expiring_soon": len(expiring_soon),

        "active_subscriptions": sum(
            company["status"] == "ACTIVE"
            and company["has_access"]
            for company in companies
        ),

        "legacy_companies": sum(
            company["status"] == "LEGACY"
            for company in companies
        ),

        "logged_in_companies": len(
            logged_in_companies
        ),

        "never_logged_in": (
            len(companies)
            - len(logged_in_companies)
        ),

        "total_users": CustomUser.objects.filter(
            tenant__isnull=False
        ).count(),

        "total_members": Member.objects.filter(
            tenant__isnull=False
        ).count(),

        "total_branches": Branch.objects.filter(
            tenant__isnull=False
        ).count(),

        "recent_companies": companies[:5],

        "upcoming_expiries": sorted(
            expiring_soon,
            key=lambda item: item["trial_ends_at"]
        ),
    })


# =================================================
# LIST ALL COMPANIES
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_companies(request):

    search = request.query_params.get(
        "search",
        ""
    ).strip().lower()

    status = request.query_params.get(
        "status",
        "ALL"
    ).upper()

    tenants = get_company_queryset()

    results = []

    for tenant in tenants:

        company = prepare_company_data(
            tenant
        )

        if search:

            searchable_text = " ".join([
                company["name"] or "",
                company["email"] or "",
                company["phone"] or "",
                company["slug"] or "",
            ]).lower()

            if search not in searchable_text:
                continue

        if status == "ACTIVE_TRIAL":

            if not (
                company["status"] == "TRIAL"
                and company["has_access"]
            ):
                continue

        elif status == "INACTIVE_TRIAL":

            if not (
                company["trial_started_at"]
                and not company["subscription_started_at"]
                and not company["subscription_ends_at"]
                and not company["has_access"]
            ):
                continue

        elif status == "INACTIVE":

            if company["has_access"]:
                continue

        elif status == "LOGGED_IN":

            if not company["has_logged_in"]:
                continue

        elif status == "NEVER_LOGGED_IN":

            if company["has_logged_in"]:
                continue

        elif status == "EXPIRING_SOON":

            if not (
                company["status"] == "TRIAL"
                and company["has_access"]
                and 0 < company["days_remaining"] <= 3
            ):
                continue

        elif status != "ALL":

            if company["display_status"] != status:
                continue

        results.append(company)

    return Response({
        "count": len(results),
        "results": results,
    })


# =================================================
# COMPANY DETAILS
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_company_details(request, tenant_id):

    tenant = get_company_queryset().filter(
        pk=tenant_id
    ).first()

    if not tenant:

        return Response({
            "error": "Company not found."
        }, status=404)

    data = prepare_company_data(
        tenant
    )

    users = CustomUser.objects.filter(
        tenant=tenant
    ).select_related(
        "branch"
    ).order_by(
        "-last_login"
    )

    data["users"] = [
        {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "last_login": user.last_login,
            "date_joined": user.date_joined,
            "branch_id": user.branch_id,
            "branch_name": (
                user.branch.name
                if user.branch
                else None
            ),
        }
        for user in users
    ]

    data["total_members"] = Member.objects.filter(
        tenant=tenant
    ).count()

    data["total_branches"] = Branch.objects.filter(
        tenant=tenant
    ).count()

    data["branches"] = list(
        Branch.objects.filter(
            tenant=tenant
        ).values(
            "id",
            "name",
            "location",
            "is_active",
        )
    )

    return Response(data)


# =================================================
# VALIDATE REQUEST DAYS
# =================================================

def get_requested_days(request):

    days = request.data.get("days")

    if type(days) is not int:

        raise ValidationError(
            "Days must be a whole number."
        )

    if not 1 <= days <= 365:

        raise ValidationError(
            "Days must be between 1 and 365."
        )

    return days


# =================================================
# EXTEND COMPANY TRIAL
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_extend_trial(request, tenant_id):

    tenant = Tenant.objects.filter(
        pk=tenant_id
    ).first()

    if not tenant:

        return Response({
            "error": "Company not found."
        }, status=404)

    try:

        days = get_requested_days(
            request
        )

        subscription = extend_trial(
            tenant,
            days
        )

        logger.info(
            "Superadmin %s extended tenant %s by %s days",
            request.user.pk,
            tenant.pk,
            days,
        )

        return Response({

            "message": (
                f"Trial extended successfully "
                f"by {days} days."
            ),

            "tenant_id": tenant.id,

            "trial_started_at": (
                subscription.trial_started_at
            ),

            "trial_ends_at": (
                subscription.trial_ends_at
            ),

            "days_remaining": (
                subscription.days_remaining
            ),

            "status": subscription.status,

            "display_status": get_trial_display_status(
                subscription
            ),

            **get_trial_extension_details(
                subscription
            ),
        })

    except ValidationError as error:

        return Response({
            "error": " ".join(error.messages)
        }, status=400)

    except Tenant.DoesNotExist:

        return Response({
            "error": "Company not found."
        }, status=404)


# =================================================
# CANCEL COMPANY TRIAL
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_cancel_trial(request, tenant_id):

    tenant = Tenant.objects.filter(
        pk=tenant_id
    ).first()

    if not tenant:

        return Response({
            "error": "Company not found."
        }, status=404)

    try:

        subscription = cancel_trial(
            tenant
        )

        logger.info(
            "Superadmin %s cancelled tenant %s trial",
            request.user.pk,
            tenant.pk,
        )

        return Response({

            "message": "Trial cancelled successfully.",

            "status": subscription.status,

            "has_access": subscription.has_access,

            "trial_ends_at": (
                subscription.trial_ends_at
            ),
        })

    except ValidationError as error:

        return Response({
            "error": " ".join(error.messages)
        }, status=400)

    except Tenant.DoesNotExist:

        return Response({
            "error": "Company not found."
        }, status=404)


# =================================================
# REACTIVATE CANCELLED TRIAL
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_reactivate_trial(request, tenant_id):

    tenant = Tenant.objects.filter(
        pk=tenant_id
    ).first()

    if not tenant:

        return Response({
            "error": "Company not found."
        }, status=404)

    try:

        days = get_requested_days(
            request
        )

        subscription = reactivate_trial(
            tenant,
            days
        )

        logger.info(
            "Superadmin %s reactivated tenant %s trial",
            request.user.pk,
            tenant.pk,
        )

        return Response({

            "message": "Trial reactivated successfully.",

            "status": subscription.status,

            "trial_ends_at": (
                subscription.trial_ends_at
            ),

            "days_remaining": (
                subscription.days_remaining
            ),

            "has_access": subscription.has_access,
        })

    except ValidationError as error:

        return Response({
            "error": " ".join(error.messages)
        }, status=400)

    except Tenant.DoesNotExist:

        return Response({
            "error": "Company not found."
        }, status=404)


# =================================================
# DEACTIVATE COMPANY
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_deactivate_company(request, tenant_id):

    tenant = Tenant.objects.filter(
        pk=tenant_id
    ).first()

    if not tenant:

        return Response({
            "error": "Company not found."
        }, status=404)

    try:

        tenant = deactivate_company(
            tenant
        )

    except Tenant.DoesNotExist:

        return Response({
            "error": "Company not found."
        }, status=404)

    logger.info(
        "Superadmin %s deactivated tenant %s",
        request.user.pk,
        tenant.pk,
    )

    return Response({

        "message": "Company deactivated successfully.",

        "is_active": tenant.is_active,
    })


# =================================================
# ACTIVATE COMPANY
# =================================================

@api_view(["POST"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_activate_company(request, tenant_id):

    tenant = Tenant.objects.filter(
        pk=tenant_id
    ).first()

    if not tenant:

        return Response({
            "error": "Company not found."
        }, status=404)

    try:

        tenant = activate_company(
            tenant
        )

    except Tenant.DoesNotExist:

        return Response({
            "error": "Company not found."
        }, status=404)

    subscription = get_company_subscription(
        tenant
    )

    logger.info(
        "Superadmin %s activated tenant %s",
        request.user.pk,
        tenant.pk,
    )

    return Response({

        "message": "Company activated successfully.",

        "is_active": tenant.is_active,

        "has_access": bool(
            subscription
            and subscription.has_access
        ),
    })


# =================================================
# PERMANENTLY DELETE COMPANY
# =================================================

@api_view(["DELETE"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_delete_company(request, tenant_id):

    try:

        with transaction.atomic():

            tenant = Tenant.objects.select_for_update().filter(
                pk=tenant_id
            ).first()

            if not tenant:

                return Response({
                    "error": "Company not found."
                }, status=404)

            # Company must be deactivated first.

            if tenant.is_active:

                return Response({
                    "error": (
                        "Deactivate the company before "
                        "permanently deleting it."
                    )
                }, status=400)

            # Confirm company name.

            confirmation = request.data.get(
                "confirmation",
                ""
            )

            if confirmation != tenant.name:

                return Response({
                    "error": (
                        "Company name confirmation "
                        "does not match."
                    )
                }, status=400)

            subscription = get_company_subscription(
                tenant
            )

            # Protect existing and paid customers.

            if subscription and (
                subscription.status in [
                    "LEGACY",
                    "ACTIVE",
                ]
                or subscription.subscription_started_at
                or subscription.subscription_ends_at
            ):

                return Response({
                    "error": (
                        "Existing and paid customers "
                        "cannot be deleted using this endpoint."
                    )
                }, status=409)

            if CustomUser.objects.filter(
                tenant=tenant,
                is_superuser=True
            ).exists():

                return Response({
                    "error": (
                        "Company contains a superuser account."
                    )
                }, status=409)

            company_name = tenant.name

            deleted_tenant_id = tenant.pk

            tenant.delete()

        logger.warning(
            "Superadmin %s deleted tenant %s",
            request.user.pk,
            deleted_tenant_id,
        )

        return Response({

            "message": (
                f"{company_name} deleted successfully."
            ),
        })

    except (
        ProtectedError,
        RestrictedError,
        IntegrityError,
    ):

        return Response({
            "error": (
                "This company has protected related records. "
                "Permanent deletion requires safe data cleanup."
            )
        }, status=409)


# =================================================
# VIEW ALL TENANT USERS AND LOGIN DETAILS
# =================================================

@api_view(["GET"])
@permission_classes([
    IsAuthenticated,
    IsSuperAdmin,
])
def superadmin_users(request):

    tenant_id = request.query_params.get(
        "tenant_id"
    )

    users = CustomUser.objects.filter(
        tenant__isnull=False
    ).select_related(
        "tenant",
        "branch",
    )

    if tenant_id:

        try:

            users = users.filter(
                tenant_id=int(tenant_id)
            )

        except (ValueError, TypeError, OverflowError):

            return Response({
                "error": "Invalid tenant ID."
            }, status=400)

    users = users.order_by(
        "-last_login",
        "-id",
    )

    results = [

        {
            "id": user.id,

            "username": user.username,

            "email": user.email,

            "role": user.role,

            "tenant_id": user.tenant_id,

            "tenant_name": user.tenant.name,

            "branch_id": user.branch_id,

            "branch_name": (
                user.branch.name
                if user.branch
                else None
            ),

            "is_active": user.is_active,

            "date_joined": user.date_joined,

            "last_login": user.last_login,

            "has_logged_in": bool(
                user.last_login
            ),
        }

        for user in users
    ]

    return Response({

        "count": len(results),

        "results": results,
    })