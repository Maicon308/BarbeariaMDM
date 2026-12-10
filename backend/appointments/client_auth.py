from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from .models import Client, CustomerAccount


class ClientTokenAuthentication(BaseAuthentication):
    """Accepts short-lived JWTs scoped to one client account."""

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if parts[0].lower() != b"bearer":
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Credencial inválida.")

        try:
            token = AccessToken(parts[1].decode("utf-8"))
            customer_id = token.get("customer_id")
            if customer_id:
                customer = CustomerAccount.objects.get(pk=customer_id)
                return customer, token
            client_id = token.get("client_id")
            if not client_id:
                raise AuthenticationFailed("A credencial nao pertence a um cliente.")
            client = Client.objects.select_related("barbershop", "account").get(pk=client_id)
        except (TokenError, UnicodeDecodeError, Client.DoesNotExist, CustomerAccount.DoesNotExist) as error:
            raise AuthenticationFailed("Credencial invalida ou expirada.") from error

        return client, token

    def authenticate_header(self, request):
        return "Bearer"
