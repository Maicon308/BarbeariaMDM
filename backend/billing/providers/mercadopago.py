import logging
from urllib.parse import quote

import requests
from django.conf import settings


logger = logging.getLogger("billing.mercadopago")
API_BASE_URL = "https://api.mercadopago.com/v1"
REQUEST_TIMEOUT = (5, 20)


class MercadoPagoApiError(Exception):
    def __init__(self, message, *, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def is_configured():
    return bool(settings.MERCADOPAGO_ACCESS_TOKEN)


def _request(method, path, *, idempotency_key=None, json=None):
    token = settings.MERCADOPAGO_ACCESS_TOKEN
    if not token:
        raise MercadoPagoApiError("MERCADOPAGO_ACCESS_TOKEN não está configurado.")

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if idempotency_key:
        headers["X-Idempotency-Key"] = str(idempotency_key)

    url = f"{API_BASE_URL}/{path.lstrip('/')}"
    try:
        response = requests.request(
            method,
            url,
            headers=headers,
            json=json,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as error:
        logger.warning("Falha de comunicação com Mercado Pago: %s", error.__class__.__name__)
        raise MercadoPagoApiError("Não foi possível conectar à API do Mercado Pago.") from error

    try:
        body = response.json() if response.content else {}
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    if not response.ok:
        message = body.get("message") or body.get("error") or "erro sem descrição"
        causes = body.get("cause") or []
        if isinstance(causes, list):
            details = [str(item.get("code") or item.get("description") or "") for item in causes if isinstance(item, dict)]
            details = [detail for detail in details if detail]
            if details:
                message = f"{message} ({', '.join(details)})"
        logger.warning("Mercado Pago respondeu HTTP %s: %s", response.status_code, message)
        raise MercadoPagoApiError(
            f"Mercado Pago HTTP {response.status_code}: {message}",
            status_code=response.status_code,
        )
    return body


def create_pix_payment(*, amount, description, payer_email, external_reference, idempotency_key):
    payload = {
        "transaction_amount": float(amount),
        "description": description[:256],
        "payment_method_id": "pix",
        "payer": {"email": payer_email},
        "external_reference": str(external_reference),
    }
    notification_url = settings.MERCADOPAGO_WEBHOOK_URL.strip()
    if notification_url.lower().startswith("https://"):
        payload["notification_url"] = notification_url

    return _request(
        "POST",
        "/payments",
        idempotency_key=idempotency_key,
        json=payload,
    )


def get_payment(payment_id):
    safe_id = quote(str(payment_id), safe="")
    return _request("GET", f"/payments/{safe_id}")
