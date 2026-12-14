"""Ayudas compartidas por las pruebas (no es un archivo de pruebas)."""
import itertools
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from caja.services import CajaService
from inventario.models import Categoria, Producto
from ventas.services import VentaService

CACHE_LOCAL = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CAPA_EN_MEMORIA = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

_contador = itertools.count(1)


@override_settings(CACHES=CACHE_LOCAL, CHANNEL_LAYERS=CAPA_EN_MEMORIA)
class PruebaBase(TestCase):
    """Las pruebas no usan el Redis real: caché y canal en memoria, y caché limpia."""

    def setUp(self):
        super().setUp()
        cache.clear()


def crear_usuario(rol="CAJERO", password="clave12345"):
    n = next(_contador)
    return get_user_model().objects.create_user(
        username=f"{rol.lower()}_{n}", password=password, documento=str(60000000 + n), rol=rol
    )


def crear_producto(nombre="Producto", precio="10.00", costo="5.00", stock=50, minimo=5, categoria=None):
    n = next(_contador)
    categoria = categoria or Categoria.objects.get_or_create(nombre="General")[0]
    return Producto.objects.create(
        codigo_barra=f"COD{n:06d}", nombre=f"{nombre} {n}", categoria=categoria,
        precio_venta=Decimal(precio), costo=Decimal(costo), stock_actual=stock, stock_minimo=minimo,
    )


def abrir_caja(usuario, saldo=100):
    return CajaService.abrir("Caja de prueba", saldo, usuario)


def vender(usuario, producto, cantidad=1, metodo="EFECTIVO", **extra):
    datos = {
        "metodo_pago": metodo,
        "items": [{"producto_id": producto.pk, "cantidad": cantidad}],
        **extra,
    }
    return VentaService.registrar(datos, usuario)


def cliente(usuario=None):
    api = APIClient()
    if usuario is not None:
        api.force_authenticate(user=usuario)
    return api
