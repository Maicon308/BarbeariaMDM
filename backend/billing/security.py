import hashlib
import hmac


def verify_mercadopago_signature(signature, request_id, data_id, secret):
    """Validate Mercado Pago's HMAC-SHA256 signature manifest."""
    if not secret:
        return True
    if not signature or not request_id or not data_id:
        return False

    parts = {}
    for component in signature.split(","):
        key, separator, value = component.strip().partition("=")
        if separator:
            parts[key.strip()] = value.strip()
    timestamp = parts.get("ts")
    received_digest = parts.get("v1")
    if not timestamp or not received_digest:
        return False

    manifest = f"id:{data_id};request-id:{request_id};ts:{timestamp};"
    expected_digest = hmac.new(
        secret.encode("utf-8"),
        manifest.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected_digest, received_digest)
