from decimal import Decimal
from unittest.mock import patch

from django.db import IntegrityError, transaction

from utils.exceptions import MargenInvalido, ProductoSinStock, RecursoNoEncontrado
from utils.testing import PruebaBase, crear_producto, crear_usuario

from .models import Categoria, KardexInventario, NotificacionStock, Producto
from .services import InventarioService, NotificacionService, ProductoService


class InventarioServiceTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.usuario = crear_usuario("ADMIN")
        self.producto = crear_producto(stock=10, minimo=5)

    def test_mover_stock_suma_y_resta_y_escribe_kardex(self):
        InventarioService.mover_stock(self.producto, -3, KardexInventario.Tipo.VENTA, 1, self.usuario)
        InventarioService.mover_stock(self.producto, 5, KardexInventario.Tipo.COMPRA, 2, self.usuario)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 12)
        movimientos = list(KardexInventario.objects.filter(producto=self.producto).order_by("pk"))
        self.assertEqual([(m.stock_anterior, m.stock_nuevo) for m in movimientos], [(10, 7), (7, 12)])
        self.assertEqual(movimientos[0].creado_por, self.usuario)

    def test_no_permite_stock_negativo(self):
        with self.assertRaises(ProductoSinStock):
            InventarioService.mover_stock(self.producto, -11, KardexInventario.Tipo.VENTA)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock_actual, 10)

    def test_bloquear_productos_exige_que_existan(self):
        with transaction.atomic():
            with self.assertRaises(RecursoNoEncontrado):
                InventarioService.bloquear_productos([self.producto.pk, 999999])

    def test_bloquear_productos_ignora_los_eliminados_salvo_que_se_pida(self):
        self.producto.eliminar()
        with transaction.atomic():
            with self.assertRaises(RecursoNoEncontrado):
                InventarioService.bloquear_productos([self.producto.pk])
            incluidos = InventarioService.bloquear_productos([self.producto.pk], solo_activos=False)
        self.assertIn(self.producto.pk, incluidos)

    def test_alerta_stock_bajo_no_se_duplica(self):
        self.producto.stock_actual = 4
        self.producto.save()
        InventarioService.actualizar_alertas(self.producto)
        InventarioService.actualizar_alertas(self.producto)
        self.assertEqual(NotificacionStock.objects.filter(producto=self.producto).count(), 1)

    def test_las_alertas_se_limpian_al_reponer_el_stock(self):
        self.producto.stock_actual = 0
        self.producto.save()
        InventarioService.actualizar_alertas(self.producto)
        self.assertEqual(NotificacionStock.objects.filter(leida=False).count(), 1)
        InventarioService.mover_stock(self.producto, 20, KardexInventario.Tipo.COMPRA)
        self.assertEqual(NotificacionStock.objects.filter(leida=False).count(), 0)

    def test_marcar_notificacion_como_leida(self):
        self.producto.stock_actual = 0
        self.producto.save()
        alerta = InventarioService.actualizar_alertas(self.producto)
        self.assertTrue(NotificacionService.marcar_leida(alerta.pk).leida)

    def test_marcar_leida_una_notificacion_inexistente(self):
        with self.assertRaises(RecursoNoEncontrado):
            NotificacionService.marcar_leida(999999)


class ProductoServiceTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.admin = crear_usuario("ADMIN")
        self.categoria = Categoria.objects.create(nombre="Bebidas")

    def datos(self, **cambios):
        base = {
            "codigo_barra": "7750000000001", "nombre": "Inca Kola", "categoria": self.categoria,
            "precio_venta": Decimal("2.50"), "costo": Decimal("1.80"), "stock_actual": 10, "stock_minimo": 5,
        }
        return {**base, **cambios}

    def test_crear_guarda_quien_lo_creo(self):
        producto = ProductoService.crear(self.datos(), self.admin)
        self.assertEqual(producto.creado_por, self.admin)
        self.assertEqual(producto.stock_estado, "DISPONIBLE")

    def test_no_se_crea_con_precio_menor_al_costo(self):
        with self.assertRaises(MargenInvalido):
            ProductoService.crear(self.datos(precio_venta=Decimal("1.00")), self.admin)
        self.assertEqual(Producto.objects.count(), 0)

    def test_precio_igual_al_costo_es_valido(self):
        ProductoService.crear(self.datos(precio_venta=Decimal("1.80")), self.admin)

    def test_actualizar_cambia_los_datos(self):
        producto = ProductoService.crear(self.datos(), self.admin)
        ProductoService.actualizar(producto.pk, {"nombre": "Inca Kola 1L"}, self.admin)
        producto.refresh_from_db()
        self.assertEqual(producto.nombre, "Inca Kola 1L")

    def test_actualizar_valida_el_margen(self):
        producto = ProductoService.crear(self.datos(), self.admin)
        with self.assertRaises(MargenInvalido):
            ProductoService.actualizar(producto.pk, {"costo": Decimal("9.00")}, self.admin)

    def test_actualizar_inexistente(self):
        with self.assertRaises(RecursoNoEncontrado):
            ProductoService.actualizar(999999, {"nombre": "X"}, self.admin)

    def test_eliminar_es_un_borrado_logico(self):
        producto = ProductoService.crear(self.datos(), self.admin)
        ProductoService.eliminar(producto.pk, self.admin)
        self.assertFalse(Producto.objects.get(pk=producto.pk).activo)
        self.assertFalse(Producto.activos.filter(pk=producto.pk).exists())
        with self.assertRaises(RecursoNoEncontrado):
            ProductoService.eliminar(producto.pk, self.admin)

    def test_el_estado_del_stock(self):
        p = crear_producto(stock=10, minimo=5)
        self.assertEqual(p.stock_estado, "DISPONIBLE")
        p.stock_actual = 5
        self.assertEqual(p.stock_estado, "STOCK BAJO")
        p.stock_actual = 0
        self.assertEqual(p.stock_estado, "AGOTADO")


class RestriccionesDeLaBaseDeDatosTests(PruebaBase):
    def test_la_base_rechaza_stock_negativo(self):
        producto = crear_producto()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Producto.objects.filter(pk=producto.pk).update(stock_actual=-1)

    def test_la_base_rechaza_precio_menor_al_costo(self):
        producto = crear_producto()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Producto.objects.filter(pk=producto.pk).update(precio_venta=Decimal("1.00"), costo=Decimal("5.00"))

    def test_el_codigo_de_barra_es_unico(self):
        producto = crear_producto()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Producto.objects.create(
                    codigo_barra=producto.codigo_barra, nombre="Duplicado", categoria=producto.categoria,
                    precio_venta=Decimal("5"), costo=Decimal("1"),
                )


class ModeloBaseTests(PruebaBase):
    def test_eliminar_desactiva_sin_borrar(self):
        categoria = Categoria.objects.create(nombre="Temporal")
        categoria.eliminar()
        self.assertTrue(Categoria.objects.filter(pk=categoria.pk).exists())
        self.assertFalse(Categoria.activos.filter(pk=categoria.pk).exists())

    def test_guarda_las_fechas_de_auditoria(self):
        categoria = Categoria.objects.create(nombre="Auditada")
        self.assertIsNotNone(categoria.creado_en)
        self.assertIsNotNone(categoria.actualizado_en)
        self.assertTrue(categoria.activo)


class BusquedaConCacheTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.arroz = crear_producto("Arroz Costeño", stock=20)
        crear_producto("Azúcar Rubia")

    def test_texto_vacio_no_busca(self):
        self.assertEqual(ProductoService.buscar_detallado("   "), ([], False))

    def test_busca_por_nombre_sin_importar_mayusculas(self):
        productos, _ = ProductoService.buscar_detallado("ARROZ")
        self.assertEqual([p.pk for p in productos], [self.arroz.pk])

    def test_busca_por_codigo_de_barra_exacto(self):
        productos, _ = ProductoService.buscar_detallado(self.arroz.codigo_barra.lower())
        self.assertEqual([p.pk for p in productos], [self.arroz.pk])

    def test_la_segunda_busqueda_sale_de_la_cache(self):
        _, primera = ProductoService.buscar_detallado("arroz")
        _, segunda = ProductoService.buscar_detallado("arroz")
        self.assertFalse(primera)
        self.assertTrue(segunda)

    def test_el_stock_siempre_es_fresco_aunque_la_busqueda_venga_de_cache(self):
        ProductoService.buscar_detallado("arroz")
        InventarioService.mover_stock(self.arroz, -5, KardexInventario.Tipo.VENTA)
        productos, desde_cache = ProductoService.buscar_detallado("arroz")
        self.assertTrue(desde_cache)
        self.assertEqual(productos[0].stock_actual, 15)

    def test_crear_un_producto_invalida_las_busquedas(self):
        admin = crear_usuario("ADMIN")
        ProductoService.buscar_detallado("arroz")
        with self.captureOnCommitCallbacks(execute=True):
            ProductoService.crear({
                "codigo_barra": "ARROZ-NUEVO", "nombre": "Arroz Extra", "categoria": self.arroz.categoria,
                "precio_venta": Decimal("5"), "costo": Decimal("3"),
            }, admin)
        productos, desde_cache = ProductoService.buscar_detallado("arroz")
        self.assertFalse(desde_cache)
        self.assertEqual(len(productos), 2)

    def test_eliminar_un_producto_invalida_las_busquedas(self):
        admin = crear_usuario("ADMIN")
        ProductoService.buscar_detallado("arroz")
        with self.captureOnCommitCallbacks(execute=True):
            ProductoService.eliminar(self.arroz.pk, admin)
        productos, desde_cache = ProductoService.buscar_detallado("arroz")
        self.assertFalse(desde_cache)
        self.assertEqual(productos, [])

    def test_un_producto_eliminado_no_aparece_ni_con_la_cache_vieja(self):
        ProductoService.buscar_detallado("arroz")
        self.arroz.eliminar()  # sin invalidar: la lista de IDs sigue en caché
        productos, desde_cache = ProductoService.buscar_detallado("arroz")
        self.assertTrue(desde_cache)
        self.assertEqual(productos, [])

    def test_si_redis_falla_se_consulta_la_base_de_datos(self):
        with patch("inventario.services.cache") as cache_falsa:
            cache_falsa.get.side_effect = RuntimeError("Redis caído")
            productos, desde_cache = ProductoService.buscar_detallado("arroz")
        self.assertFalse(desde_cache)
        self.assertEqual([p.pk for p in productos], [self.arroz.pk])

    def test_buscar_devuelve_solo_la_lista(self):
        self.assertEqual([p.pk for p in ProductoService.buscar("arroz")], [self.arroz.pk])
