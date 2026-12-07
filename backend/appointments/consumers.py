from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import Barbershop


class AvailabilityConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.shop_slug = self.scope["url_route"]["kwargs"]["slug"]
        self.group_name = f"shop_{self.shop_slug}"
        if not await self.active_shop_exists(self.shop_slug):
            await self.close()
            return
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    @database_sync_to_async
    def active_shop_exists(self, slug):
        return Barbershop.objects.filter(slug=slug, is_active=True).exists()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def availability_changed(self, event):
        await self.send_json(
            {
                "type": "availability.changed",
                "date": event["date"],
            }
        )
