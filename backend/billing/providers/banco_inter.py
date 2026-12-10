import logging
import hashlib
import os
from pathlib import Path
from urllib.parse import quote

import requests
from django.core.cache import cache


logger = logging.getLogger("billing.inter")
SCOPES = "cob.write cob.read webhook.write webhook.read"
TOKEN_CACHE_KEY = "billing:banco-inter:oauth-token:v1"


class InterApiError(Exception):
    """Safe-to-report Banco Inter integration error."""


def _config():
    cert_path = os.getenv("INTER_CERT_PATH", "")
    key_path = os.getenv("INTER_KEY_PATH", "")
    return {
        "client_id": os.getenv("INTER_CLIENT_ID", "").strip(),
        "client_secret": os.getenv("INTER_CLIENT_SECRET", "").strip(),
        "cert_path": cert_path,
        "key_path": key_path,
        "pix_key": os.getenv("INTER_PIX_KEY", "").strip(),
        "sandbox": os.getenv("INTER_SANDBOX", "false").lower() == "true",
    }


def is_configured():
    config = _config()
    return bool(
        config["client_id"]
        and config["client_secret"]
        and config["pix_key"]
        and config["cert_path"]
        and config["key_path"]
        and Path(config["cert_path"]).is_file()
        and Path(config["key_path"]).is_file()
    )


def _base_url(config):
    if config["sandbox"]:
        return os.getenv("INTER_SANDBOX_BASE_URL", "https://cdpj-sandbox.partners.bancointer.com.br").rstrip("/")
    return os.getenv("INTER_BASE_URL", "https://cdpj.partners.bancointer.com.br").rstrip("/")


def _token_cache_key(config):
    integration = f"{config['client_id']}|{_base_url(config)}".encode("utf-8")
    return f"{TOKEN_CACHE_KEY}:{hashlib.sha256(integration).hexdigest()[:20]}"


def _request(method, endpoint, *, data=None, json=None, headers=None):
    config = _config()
    if not is_configured():
        raise InterApiError("A integração Pix do Inter não está configurada.")
    try:
        token = cache.get(_token_cache_key(config))
    except Exception:
        logger.warning("Cache Redis indisponível ao consultar token Inter")
        token = None
    if not token:
        try:
            response = requests.post(
                f"{_base_url(config)}/oauth/v2/token",
                data={
                    "client_id": config["client_id"],
                    "client_secret": config["client_secret"],
                    "grant_type": "client_credentials",
                    "scope": SCOPES,
                },
                cert=(config["cert_path"], config["key_path"]),
                timeout=(5, 20),
            )
            response.raise_for_status()
            payload = response.json()
            token = payload["access_token"]
            expires_in = int(payload.get("expires_in", 3600))
        except (requests.RequestException, ValueError, KeyError) as error:
            logger.exception("Falha de autenticação mTLS/OAuth com o Inter")
            raise InterApiError("Não foi possível autenticar na API Pix do Inter.") from error
        try:
            cache.set(_token_cache_key(config), token, timeout=max(60, min(expires_in - 60, 3500)))
        except Exception:
            logger.warning("Token Inter obtido, mas não foi possível armazená-lo no Redis")

    request_headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    try:
        response = requests.request(
            method,
            f"{_base_url(config)}{endpoint}",
            json=json,
            data=data,
            headers=request_headers,
            cert=(config["cert_path"], config["key_path"]),
            timeout=(5, 20),
        )
        response.raise_for_status()
        return response.json() if response.content else {}
    except (requests.RequestException, ValueError) as error:
        status_code = getattr(getattr(error, "response", None), "status_code", None)
        logger.exception("Falha na API Pix do Inter (HTTP %s, %s)", status_code, endpoint)
        raise InterApiError("A API Pix do Inter não concluiu a operação.") from error


def create_immediate_charge(txid, amount, description):
    config = _config()
    payload = _request(
        "PUT",
        f"/pix/v2/cob/{txid}",
        json={
            "calendario": {"expiracao": 3600},
            "valor": {"original": f"{amount:.2f}"},
            "chave": config["pix_key"],
            "solicitacaoPagador": description[:140],
        },
    )
    if payload.get("txid") != txid or not payload.get("pixCopiaECola"):
        logger.error("Resposta incompleta ao criar cobrança Pix no Inter")
        raise InterApiError("O Inter não retornou os dados da cobrança Pix.")
    return payload


def get_immediate_charge(txid):
    return _request("GET", f"/pix/v2/cob/{txid}")


def register_pix_webhook(callback_url):
    config = _config()
    if not callback_url.startswith("https://"):
        raise InterApiError("O endereço do webhook precisa usar HTTPS.")
    encoded_key = quote(config["pix_key"], safe="")
    return _request(
        "PUT",
        f"/pix/v2/webhook/{encoded_key}",
        json={"webhookUrl": callback_url},
    )



