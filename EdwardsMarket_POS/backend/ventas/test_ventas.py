from decimal import Decimal

from caja.models import Caja, MovimientoCaja
from caja.services import CajaService
from inventario.models import KardexInventario, NotificacionStock
from utils.exceptions import (
    AccesoNoAutorizado,
    CajaNoAbierta,
    CantidadInvalida,
    DescuentoInvalido,
    MetodoPagoInvalido,
    MotivoAnulacionRequerido,
    ProductoSinStock,
    RecursoNoEncontrado,
    VentaSinItems,
    VentaYaAnulada,
)
from utils.testing import PruebaBase, abrir_caja, crear_producto, crear_usuario, vender

from .models import DetalleVenta, Venta
from .services import VentaService


class RegistrarVentaTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.caja = abrir_caja(self.cajero, 100)
        self.arroz = crear_producto("Arroz", precio="4.80", costo="3.90", stock=40, minimo=10)

    def test_calcula_igv_y_total_con_precios_que_ya_incluyen_igv(self):
        venta = vender(self.cajero, self.arroz, 3)  # 3 x 4.80 = 14.40
        self.assertEqual(venta.total, Decimal("14.40"))
        self.assertEqual(venta.igv, Decimal("2.20"))
        self.assertEqual(venta.subtotal, Decimal("12.20"))
        self.assertEqual(venta.estado, Venta.Estado.COMPLETADA)

    def test_descuenta_el_stock_y_escribe_el_kardex(self):
        venta = vender(self.cajero, self.arroz, 3)
        self.arroz.refresh_from_db()
        self.assertEqual(self.arroz.stock_actual, 37)
        kardex = KardexInventario.objects.get(producto=self.arroz)
        self.assertEqual(kardex.tipo_movimiento, KardexInventario.Tipo.VENTA)
        self.assertEqual((kardex.cantidad, kardex.stock_anterior, kardex.stock_nuevo), (3, 40, 37))
        self.assertEqual(kardex.referencia_id, venta.pk)

    def test_la_venta_en_efectivo_ingresa_a_la_caja(self):
        vender(self.cajero, self.arroz, 3)
        movimiento = MovimientoCaja.objects.get(caja=self.caja)
        self.assertEqual(movimiento.tipo, MovimientoCaja.Tipo.INGRESO)
        self.assertEqual(movimiento.monto, Decimal("14.40"))
        self.assertEqual(CajaService.saldo_esperado(self.caja), Decimal("114.40"))

    def test_las_ventas_digitales_no_mueven_el_efectivo_de_la_caja(self):
        for metodo in ("YAPE", "PLIN", "TARJETA", "TRANSFERENCIA"):
            vender(self.cajero, self.arroz, 1, metodo=metodo)
        self.assertEqual(MovimientoCaja.objects.filter(caja=self.caja).count(), 0)

    def test_guarda_el_detalle_con_el_costo_historico(self):
        venta = vender(self.cajero, self.arroz, 2)
        self.arroz.costo = Decimal("4.00")
        self.arroz.save()
        detalle = DetalleVenta.objects.get(venta=venta)
        self.assertEqual(detalle.cantidad, 2)
        self.assertEqual(detalle.precio_unitario, Decimal("4.80"))
        self.assertEqual(detalle.costo_unitario_historico, Decimal("3.90"))

    def test_los_productos_repetidos_se_suman_en_una_linea(self):
        venta = VentaService.registrar({
            "metodo_pago": "EFECTIVO",
            "items": [{"producto_id": self.arroz.pk, "cantidad": 2}, {"producto_id": self.arroz.pk, "cantidad": 3}],
        }, self.cajero)
        detalles = list(venta.detalles.all())
        self.assertEqual(len(detalles), 1)
        self.assertEqual(detalles[0].cantidad, 5)

    def test_sin_caja_abierta_no_se_vende(self):
        sin_caja = crear_usuario("CAJERO")
        with self.assertRaises(CajaNoAbierta):
            vender(sin_caja, self.arroz, 1)
        self.arroz.refresh_from_db()
        self.assertEqual(self.arroz.stock_actual, 40)

    def test_sin_stock_suficiente_no_deja_nada_a_medias(self):
        with self.assertRaises(ProductoSinStock):
            vender(self.cajero, self.arroz, 41)
        self.arroz.refresh_from_db()
        self.assertEqual(self.arroz.stock_actual, 40)
        self.assertEqual(Venta.objects.count(), 0)
        self.assertEqual(KardexInventario.objects.count(), 0)

    def test_un_producto_agotado_no_se_vende(self):
        agotado = crear_producto("Agua", stock=0)
        with self.assertRaises(ProductoSinStock):
            vender(self.cajero, agotado, 1)

    def test_datos_invalidos(self):
        casos = [
            (VentaSinItems, {"metodo_pago": "EFECTIVO", "items": []}),
            (CantidadInvalida, {"metodo_pago": "EFECTIVO", "items": [{"producto_id": self.arroz.pk, "cantidad": 0}]}),
            (CantidadInvalida, {"metodo_pago": "EFECTIVO", "items": [{"producto_id": self.arroz.pk}]}),
            (MetodoPagoInvalido, {"metodo_pago": "BITCOIN", "items": [{"producto_id": self.arroz.pk, "cantidad": 1}]}),
            (RecursoNoEncontrado, {"metodo_pago": "EFECTIVO", "items": [{"producto_id": 999999, "cantidad": 1}]}),
        ]
        for excepcion, datos in casos:
            with self.subTest(excepcion=excepcion.__name__), self.assertRaises(excepcion):
                VentaService.registrar(datos, self.cajero)

    def test_un_producto_eliminado_no_se_puede_vender(self):
        self.arroz.eliminar()
        with self.assertRaises(RecursoNoEncontrado):
            vender(self.cajero, self.arroz, 1)


class PoliticasDeDescuentoEnVentasTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        abrir_caja(self.cajero)
        self.producto = crear_producto(precio="10.00", stock=100)

    def test_politica_por_monto(self):
        venta = vender(self.cajero, self.producto, 10, politica="MONTO")  # S/ 100 -> 5%
        self.assertEqual(venta.descuento, Decimal("5.00"))
        self.assertEqual(venta.total, Decimal("95.00"))

    def test_politica_por_volumen(self):
        venta = vender(self.cajero, self.producto, 12, politica="VOLUMEN")  # 12 unidades -> 5% de 120
        self.assertEqual(venta.descuento, Decimal("6.00"))
        self.assertEqual(venta.total, Decimal("114.00"))

    def test_sin_politica_no_hay_descuento(self):
        self.assertEqual(vender(self.cajero, self.producto, 10).descuento, Decimal("0.00"))

    def test_el_cajero_no_puede_aplicar_descuento_manual(self):
        with self.assertRaises(AccesoNoAutorizado):
            vender(self.cajero, self.producto, 1, politica="MANUAL", descuento="2.00")

    def test_el_supervisor_si_puede_aplicar_descuento_manual(self):
        supervisor = crear_usuario("SUPERVISOR")
        abrir_caja(supervisor)
        venta = vender(supervisor, self.producto, 1, politica="MANUAL", descuento="2.00")
        self.assertEqual(venta.descuento, Decimal("2.00"))
        self.assertEqual(venta.total, Decimal("8.00"))

    def test_descuento_manual_mayor_al_total(self):
        supervisor = crear_usuario("SUPERVISOR")
        abrir_caja(supervisor)
        with self.assertRaises(DescuentoInvalido):
            vender(supervisor, self.producto, 1, politica="MANUAL", descuento="50")

    def test_descuento_manual_que_no_es_numero(self):
        supervisor = crear_usuario("SUPERVISOR")
        abrir_caja(supervisor)
        with self.assertRaises(DescuentoInvalido):
            vender(supervisor, self.producto, 1, politica="MANUAL", descuento="mucho")

    def test_politica_desconocida(self):
        with self.assertRaises(DescuentoInvalido):
            vender(self.cajero, self.producto, 1, politica="REGALO")


class PrevisualizarVentaTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.producto = crear_producto(precio="10.00", stock=5)

    def test_calcula_el_ticket_sin_guardar_nada(self):
        r = VentaService.previsualizar(
            {"politica": "MONTO", "items": [{"producto_id": self.producto.pk, "cantidad": 5}]}, self.cajero)
        self.assertEqual(r["bruto"], Decimal("50.00"))
        self.assertEqual(r["descuento"], Decimal("0.00"))
        self.assertEqual(r["items"][0]["stock_suficiente"], True)
        self.assertEqual(Venta.objects.count(), 0)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 5)

    def test_avisa_cuando_el_stock_no_alcanza_pero_no_falla(self):
        r = VentaService.previsualizar({"items": [{"producto_id": self.producto.pk, "cantidad": 6}]}, self.cajero)
        self.assertEqual(r["items"][0]["stock_suficiente"], False)

    def test_producto_inexistente(self):
        with self.assertRaises(RecursoNoEncontrado):
            VentaService.previsualizar({"items": [{"producto_id": 999999, "cantidad": 1}]}, self.cajero)


class AlertasDeStockEnVentasTests(PruebaBase):
    def test_bajar_del_minimo_y_agotar_genera_alertas(self):
        cajero = crear_usuario("CAJERO")
        abrir_caja(cajero)
        producto = crear_producto(stock=6, minimo=5)

        vender(cajero, producto, 2)  # quedan 4: stock bajo
        alerta = NotificacionStock.objects.get(producto=producto, leida=False)
        self.assertEqual(alerta.tipo_alerta, NotificacionStock.Alerta.STOCK_BAJO)

        vender(cajero, producto, 4)  # quedan 0: agotado
        pendientes = NotificacionStock.objects.filter(producto=producto, leida=False)
        self.assertEqual(pendientes.count(), 1)
        self.assertEqual(pendientes.get().tipo_alerta, NotificacionStock.Alerta.SIN_STOCK)
        self.assertEqual(NotificacionStock.objects.filter(producto=producto).count(), 2)


class AnularVentaTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.supervisor = crear_usuario("SUPERVISOR")
        self.caja = abrir_caja(self.cajero, 100)
        self.producto = crear_producto("Arroz", precio="4.80", costo="3.50", stock=40)
        self.venta = vender(self.cajero, self.producto, 3)

    def test_anular_repone_el_stock_y_registra_el_egreso(self):
        VentaService.anular(self.venta.pk, "Error de digitación", self.supervisor)

        self.venta.refresh_from_db()
        self.assertEqual(self.venta.estado, Venta.Estado.ANULADA)
        self.assertEqual(self.venta.motivo_anulacion, "Error de digitación")
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 40)
        self.assertEqual(MovimientoCaja.objects.filter(caja=self.caja, tipo=MovimientoCaja.Tipo.EGRESO).count(), 1)
        self.assertEqual(CajaService.saldo_esperado(self.caja), Decimal("100"))
        self.assertTrue(KardexInventario.objects.filter(tipo_movimiento=KardexInventario.Tipo.ANULACION).exists())

    def test_no_se_anula_dos_veces(self):
        VentaService.anular(self.venta.pk, "Motivo", self.supervisor)
        with self.assertRaises(VentaYaAnulada):
            VentaService.anular(self.venta.pk, "Otra vez", self.supervisor)

    def test_el_motivo_es_obligatorio(self):
        for motivo in ("", "   ", None):
            with self.subTest(motivo=motivo), self.assertRaises(MotivoAnulacionRequerido):
                VentaService.anular(self.venta.pk, motivo, self.supervisor)
        self.venta.refresh_from_db()
        self.assertEqual(self.venta.estado, Venta.Estado.COMPLETADA)

    def test_venta_inexistente(self):
        with self.assertRaises(RecursoNoEncontrado):
            VentaService.anular(999999, "Motivo", self.supervisor)

    def test_anular_con_la_caja_cerrada_repone_stock_pero_no_toca_la_caja(self):
        CajaService.cerrar(self.caja.pk, "114.40", self.cajero)
        VentaService.anular(self.venta.pk, "Devolución", self.supervisor)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 40)
        self.assertEqual(MovimientoCaja.objects.filter(caja=self.caja).count(), 1)  # solo el ingreso original
        self.assertEqual(Caja.objects.get(pk=self.caja.pk).estado, Caja.Estado.CERRADA)

    def test_anular_una_venta_digital_no_genera_egreso(self):
        venta = vender(self.cajero, self.producto, 1, metodo="YAPE")
        VentaService.anular(venta.pk, "Cliente se arrepintió", self.supervisor)
        self.assertEqual(MovimientoCaja.objects.filter(caja=self.caja).count(), 1)
