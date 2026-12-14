"""Publicación de eventos en tiempo real (WebSockets vía Django Channels).

Es el único punto por el que la lógica de negocio habla con el canal: los servicios
llaman a publicar_evento() y no saben quién escucha ni si Redis está disponible.
"""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)

GRUPO_ALERTAS = "alertas_stock"
TIPO_MENSAJE = "evento.stock"  # lo atiende AlertasStockConsumer.evento_stock


def publicar_evento(datos):
    """Envía `datos` (un dict serializable) a todos los clientes conectados.
    Si el canal falla, solo se registra una advertencia: nunca rompe la venta."""
    try:
        capa = get_channel_layer()
        if capa is None:
            return
        async_to_sync(capa.group_send)(GRUPO_ALERTAS, {"type": TIPO_MENSAJE, "datos": datos})
    except Exception:
        logger.warning("No se pudo publicar el evento en tiempo real.", exc_info=True)
