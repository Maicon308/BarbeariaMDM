import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def publish_availability_change(shop_slug, service_date):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    try:
        async_to_sync(channel_layer.group_send)(
            f"shop_{shop_slug}",
            {
                "type": "availability.changed",
                "date": service_date,
            },
        )
    except Exception:
        logger.exception("Falha ao publicar atualização da agenda da barbearia %s", shop_slug)
