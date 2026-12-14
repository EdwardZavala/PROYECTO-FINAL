from decimal import Decimal

from inventario.models import KardexInventario, NotificacionStock, Proveedor
from inventario.services import InventarioService
from utils.exceptions import (
    CantidadInvalida,
    MargenInvalido,
    MontoInvalido,
    RecursoNoEncontrado,
    VentaSinItems,
)
from utils.testing import PruebaBase, cliente, crear_producto, crear_usuario

from .models import Compra, DetalleCompra
from .services import CompraService


class CompraServiceTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.admin = crear_usuario("ADMIN")
        self.proveedor = Proveedor.objects.create(nombre="Distribuidora SAC", ruc="20123456789")
        self.producto = crear_producto(precio="10.00", costo="5.00", stock=10, minimo=5)

    def datos(self, cantidad=5, costo="6.00", **cambios):
        base = {
            "proveedor_id": self.proveedor.pk,
            "items": [{"producto_id": self.producto.pk, "cantidad": cantidad, "costo_unitario": costo}],
        }
        return {**base, **cambios}

    def test_registrar_suma_stock_y_calcula_el_total(self):
        compra = CompraService.registrar(self.datos(5, "6.00"), self.admin)
        self.assertEqual(compra.total, Decimal("30.00"))
        self.assertEqual(compra.proveedor, self.proveedor)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 15)
        detalle = DetalleCompra.objects.get(compra=compra)
        self.assertEqual((detalle.cantidad, detalle.subtotal), (5, Decimal("30.00")))

    def test_escribe_el_kardex_de_compra(self):
        compra = CompraService.registrar(self.datos(), self.admin)
        kardex = KardexInventario.objects.get(producto=self.producto)
        self.assertEqual(kardex.tipo_movimiento, KardexInventario.Tipo.COMPRA)
        self.assertEqual((kardex.stock_anterior, kardex.stock_nuevo), (10, 15))
        self.assertEqual(kardex.referencia_id, compra.pk)

    def test_actualiza_el_costo_del_producto(self):
        CompraService.registrar(self.datos(costo="6.00"), self.admin)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.costo, Decimal("6.00"))

    def test_un_costo_mayor_al_precio_de_venta_se_rechaza_y_se_deshace_todo(self):
        with self.assertRaises(MargenInvalido):
            CompraService.registrar(self.datos(costo="12.00"), self.admin)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 10)
        self.assertEqual(self.producto.costo, Decimal("5.00"))
        self.assertEqual(Compra.objects.count(), 0)

    def test_reponer_stock_limpia_la_alerta(self):
        InventarioService.mover_stock(self.producto, -8, KardexInventario.Tipo.VENTA)  # queda 2: alerta
        self.assertEqual(NotificacionStock.objects.filter(leida=False).count(), 1)
        CompraService.registrar(self.datos(20), self.admin)
        self.assertEqual(NotificacionStock.objects.filter(leida=False).count(), 0)

    def test_varias_lineas(self):
        otro = crear_producto(precio="8.00", costo="4.00", stock=0)
        compra = CompraService.registrar({
            "proveedor_id": self.proveedor.pk,
            "items": [
                {"producto_id": self.producto.pk, "cantidad": 2, "costo_unitario": "5.00"},
                {"producto_id": otro.pk, "cantidad": 3, "costo_unitario": "4.00"},
            ],
        }, self.admin)
        self.assertEqual(compra.total, Decimal("22.00"))
        self.assertEqual(compra.detalles.count(), 2)

    def test_datos_invalidos(self):
        casos = [
            (RecursoNoEncontrado, self.datos(proveedor_id=999999)),
            (VentaSinItems, self.datos(items=[])),
            (CantidadInvalida, self.datos(cantidad=0)),
            (MontoInvalido, self.datos(costo="-1")),
            (CantidadInvalida, self.datos(items=[{"producto_id": self.producto.pk}])),
            (RecursoNoEncontrado, self.datos(items=[{"producto_id": 999999, "cantidad": 1, "costo_unitario": "1"}])),
        ]
        for excepcion, datos in casos:
            with self.subTest(excepcion=excepcion.__name__), self.assertRaises(excepcion):
                CompraService.registrar(datos, self.admin)
        self.assertEqual(Compra.objects.count(), 0)

    def test_proveedor_eliminado_no_se_puede_usar(self):
        self.proveedor.eliminar()
        with self.assertRaises(RecursoNoEncontrado):
            CompraService.registrar(self.datos(), self.admin)


class ComprasApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.admin = cliente(crear_usuario("ADMIN"))
        self.cajero = cliente(crear_usuario("CAJERO"))
        self.proveedor = Proveedor.objects.create(nombre="Distribuidora SAC", ruc="20123456789")
        self.producto = crear_producto(precio="10.00", costo="5.00", stock=10)

    def cuerpo(self, **cambios):
        base = {
            "proveedor_id": self.proveedor.pk,
            "items": [{"producto_id": self.producto.pk, "cantidad": 5, "costo_unitario": "6.00"}],
        }
        return {**base, **cambios}

    def test_el_admin_registra_una_compra(self):
        r = self.admin.post("/api/compras/", self.cuerpo(), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["total"], "30.00")
        self.assertEqual(r.data["detalles"][0]["producto_nombre"], self.producto.nombre)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 15)

    def test_el_cajero_no_puede_comprar_ni_ver_compras(self):
        self.assertEqual(self.cajero.post("/api/compras/", self.cuerpo(), format="json").status_code, 403)
        self.assertEqual(self.cajero.get("/api/compras/").status_code, 403)

    def test_lista_y_detalle_de_compras(self):
        creada = self.admin.post("/api/compras/", self.cuerpo(), format="json")
        self.assertEqual(self.admin.get("/api/compras/").data["count"], 1)
        self.assertEqual(self.admin.get(f"/api/compras/{creada.data['id']}/").status_code, 200)

    def test_errores_de_dominio_y_de_validacion(self):
        r = self.admin.post("/api/compras/", self.cuerpo(proveedor_id=999999), format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (404, "RecursoNoEncontrado"))

        r = self.admin.post("/api/compras/", self.cuerpo(items=[
            {"producto_id": self.producto.pk, "cantidad": 1, "costo_unitario": "50.00"}]), format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (400, "MargenInvalido"))

        self.assertEqual(self.admin.post("/api/compras/", self.cuerpo(items=[]), format="json").status_code, 400)
        self.assertEqual(self.admin.post("/api/compras/", {}, format="json").status_code, 400)
