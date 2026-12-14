from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from caja.services import CajaService
from inventario.models import Categoria, Producto
from utils.exceptions import DescuentoInvalido

from .services import VentaService
from .strategies import (
    DescuentoManual,
    DescuentoPorMonto,
    DescuentoPorVolumen,
    LineaVenta,
    SinDescuento,
)


def linea(cantidad, precio="10.00", pid=1):
    return LineaVenta(pid, "Producto", cantidad, Decimal(precio))


class PoliticasDescuentoTests(SimpleTestCase):
    """Las estrategias son Python puro: se prueban sin base de datos."""

    def test_sin_descuento(self):
        self.assertEqual(SinDescuento().calcular([linea(5)]), Decimal("0.00"))

    def test_volumen_aplica_desde_12_unidades(self):
        self.assertEqual(DescuentoPorVolumen().calcular([linea(12)]), Decimal("6.00"))  # 5% de 120
        self.assertEqual(DescuentoPorVolumen().calcular([linea(11)]), Decimal("0.00"))

    def test_monto_por_tramos(self):
        politica = DescuentoPorMonto()
        self.assertEqual(politica.calcular([linea(1, "99.99")]), Decimal("0.00"))
        self.assertEqual(politica.calcular([linea(1, "100.00")]), Decimal("5.00"))
        self.assertEqual(politica.calcular([linea(1, "200.00")]), Decimal("20.00"))

    def test_manual(self):
        self.assertEqual(DescuentoManual("3.50").calcular([linea(1)]), Decimal("3.50"))


class PoliticaFija:
    codigo = "FIJA"
    descripcion = "Descuento fijo de prueba"

    def __init__(self, monto):
        self.monto = Decimal(monto)

    def calcular(self, lineas):
        return self.monto


class VentaConPoliticaInyectadaTests(TestCase):
    """Demuestra el desacoplamiento: el servicio funciona con cualquier política."""

    def setUp(self):
        self.cajero = get_user_model().objects.create_user(
            "t_cajero", password="x", documento="71111111"
        )
        categoria = Categoria.objects.create(nombre="Pruebas")
        self.producto = Producto.objects.create(
            codigo_barra="TEST001", nombre="Producto de prueba", categoria=categoria,
            precio_venta=Decimal("10.00"), costo=Decimal("5.00"), stock_actual=50, stock_minimo=5,
        )
        CajaService.abrir("Caja test", 0, self.cajero)
        self.datos = {
            "metodo_pago": "EFECTIVO",
            "items": [{"producto_id": self.producto.pk, "cantidad": 2}],
        }

    def test_el_servicio_usa_la_politica_que_recibe(self):
        venta = VentaService.registrar(self.datos, self.cajero, politica=PoliticaFija("1.00"))
        self.assertEqual(venta.descuento, Decimal("1.00"))
        self.assertEqual(venta.total, Decimal("19.00"))

    def test_descuento_mayor_al_total_se_rechaza(self):
        with self.assertRaises(DescuentoInvalido):
            VentaService.registrar(self.datos, self.cajero, politica=PoliticaFija("999"))
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 50)  # no se descontó nada
