from rest_framework.decorators import (
    api_view,
    permission_classes,
)

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from .services import get_subscription
from .serializers import SubscriptionSerializer


# =================================================
# GET CURRENT TENANT SUBSCRIPTION
# =================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def subscription_status(request):

    tenant = request.user.tenant

    if not tenant:
        return Response(
            {"error": "Tenant not found."},
            status=status.HTTP_400_BAD_REQUEST
        )

    subscription = get_subscription(tenant)

    if not subscription:

        return Response(
            {
                "status": "NO_SUBSCRIPTION",
                "has_access": False,
                "days_remaining": 0,
            },
            status=status.HTTP_200_OK
        )

    serializer = SubscriptionSerializer(subscription)

    return Response(
        serializer.data,
        status=status.HTTP_200_OK
    )