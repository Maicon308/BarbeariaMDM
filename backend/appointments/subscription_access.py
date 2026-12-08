from rest_framework.exceptions import APIException
from rest_framework import status
from django.utils import timezone

from .models import ShopSubscription


class SubscriptionExpired(APIException):
    status_code = status.HTTP_402_PAYMENT_REQUIRED
    default_code = "subscription_expired"
    default_detail = {
        "code": "subscription_expired",
        "message": "O período de acesso terminou. Escolha um plano para continuar.",
    }


def shop_subscription_is_active(shop):
    try:
        subscription = shop.subscription
    except ShopSubscription.DoesNotExist:
        return False
    return subscription.ends_at > timezone.now()


def require_shop_subscription(shop):
    if not shop_subscription_is_active(shop):
        raise SubscriptionExpired()
