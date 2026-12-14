from decimal import Decimal
from unittest.mock import patch

from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework_simplejwt.tokens import AccessToken

from caja.services import CajaService
from config.asgi import application
from ventas.services import VentaService

from .models import Categoria, Producto
from .realtime import GRUPO_ALERTAS, TIPO_MENSAJE

ORIGEN = [(b"origin", b"http://localhost")]
CAPA_EN_MEMORIA = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}


def crear_cajero(documento="72222222"):
    return get_user_model().objects.create_user("ws_cajero", password="x", documento=documento)


@override_settings(CHANNEL_LAYERS=CAPA_EN_MEMORIA)
class WebSocketAlertasTests(TransactionTestCase):
    """Prueba del canal real: autenticación JWT y entrega de eventos."""

    def setUp(self):
        self.usuario = crear_cajero()
        self.token = str(AccessToken.for_user(self.usuario))

    async def test_rechaza_conexion_sin_token(self):
        comunicador = WebsocketCommunicator(application, "/ws/alertas-stock/", headers=ORIGEN)
        conectado, _ = await comunicador.connect()
        self.assertFalse(conectado)

    async def test_rechaza_token_invalido(self):
        comunicador = WebsocketCommunicator(
            application, "/ws/alertas-stock/?token=basura", headers=ORIGEN
        )
        conectado, _ = await comunicador.connect()
        self.assertFalse(conectado)

    async def test_cliente_autenticado_recibe_los_eventos(self):
        comunicador = WebsocketCommunicator(
            application, f"/ws/alertas-stock/?token={self.token}", headers=ORIGEN
        )
        conectado, _ = await comunicador.connect()
        self.assertTrue(conectado)
        saludo = await comunicador.receive_json_from()
        self.assertEqual(saludo["tipo"], "conectado")

        await get_channel_layer().group_send(
            GRUPO_ALERTAS,
            {"type": TIPO_MENSAJE, "datos": {"tipo": "alerta_stock", "mensaje": "prueba"}},
        )
        recibido = await comunicador.receive_json_from()
        self.assertEqual(recibido["tipo"], "alerta_stock")
        await comunicador.disconnect()


class PublicacionDesdeLosServiciosTests(TestCase):
    """La lógica de negocio publica eventos sin conocer el canal."""

    def setUp(self):
        self.cajero = crear_cajero("73333333")
        categoria = Categoria.objects.create(nombre="Tiempo real")
        self.producto = Producto.objects.create(
            codigo_barra="RT001", nombre="Producto RT", categoria=categoria,
            precio_venta=Decimal("10.00"), costo=Decimal("5.00"), stock_actual=10, stock_minimo=5,
        )
        CajaService.abrir("Caja RT", 0, self.cajero)

    def vender(self, cantidad):
        return VentaService.registrar(
            {"metodo_pago": "EFECTIVO", "items": [{"producto_id": self.producto.pk, "cantidad": cantidad}]},
            self.cajero,
        )

    def test_la_venta_publica_el_nuevo_stock(self):
        with patch("inventario.services.publicar_evento") as publicar:
            with self.captureOnCommitCallbacks(execute=True):
                self.vender(2)
        eventos = [llamada.args[0] for llamada in publicar.call_args_list]
        stock = [e for e in eventos if e["tipo"] == "stock_actualizado"]
        self.assertEqual(stock[0]["stock_actual"], 8)

    def test_se_publica_alerta_al_bajar_del_minimo(self):
        with patch("inventario.services.publicar_evento") as publicar:
            with self.captureOnCommitCallbacks(execute=True):
                self.vender(6)  # quedan 4, el mínimo es 5
        tipos = [llamada.args[0]["tipo"] for llamada in publicar.call_args_list]
        self.assertIn("alerta_stock", tipos)

    def test_no_se_publica_nada_si_la_venta_falla(self):
        with patch("inventario.services.publicar_evento") as publicar:
            with self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(Exception):
                    self.vender(999)  # no hay stock suficiente
        publicar.assert_not_called()

    def test_la_venta_funciona_aunque_el_canal_este_caido(self):
        with patch("inventario.realtime.get_channel_layer", side_effect=RuntimeError("Redis caído")):
            with self.captureOnCommitCallbacks(execute=True):
                venta = self.vender(1)
        self.assertEqual(venta.estado, "COMPLETADA")
