from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .realtime import GRUPO_ALERTAS


class AlertasStockConsumer(AsyncJsonWebsocketConsumer):
    """Cada cliente conectado recibe los cambios de stock y las alertas al instante."""

    async def connect(self):
        usuario = self.scope.get("user")
        if usuario is None or not usuario.is_authenticated:
            await self.close()  # sin token válido: se rechaza la conexión
            return
        await self.channel_layer.group_add(GRUPO_ALERTAS, self.channel_name)
        await self.accept()
        await self.send_json({"tipo": "conectado", "usuario": usuario.username, "rol": usuario.rol})

    async def disconnect(self, code):
        await self.channel_layer.group_discard(GRUPO_ALERTAS, self.channel_name)

    async def evento_stock(self, evento):
        await self.send_json(evento["datos"])
