from inventario.models import Categoria, KardexInventario, NotificacionStock, Producto
from inventario.services import InventarioService
from utils.testing import PruebaBase, cliente, crear_producto, crear_usuario


class ProductosApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.admin = cliente(crear_usuario("ADMIN"))
        self.supervisor = cliente(crear_usuario("SUPERVISOR"))
        self.cajero = cliente(crear_usuario("CAJERO"))
        self.categoria = Categoria.objects.create(nombre="Bebidas")

    def datos(self, **cambios):
        base = {
            "codigo_barra": "7750000000099", "nombre": "Inca Kola 500ml", "categoria": self.categoria.pk,
            "precio_venta": "2.50", "costo": "1.80", "stock_actual": 12, "stock_minimo": 5,
        }
        return {**base, **cambios}

    def test_el_admin_crea_un_producto(self):
        r = self.admin.post("/api/productos/", self.datos(), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["stock_estado"], "DISPONIBLE")
        self.assertEqual(r.data["categoria_nombre"], "Bebidas")
        self.assertEqual(r.data["costo"], "1.80")

    def test_el_supervisor_tambien_puede_crear(self):
        self.assertEqual(self.supervisor.post("/api/productos/", self.datos(), format="json").status_code, 201)

    def test_el_cajero_no_puede_crear_editar_ni_eliminar(self):
        producto = crear_producto()
        self.assertEqual(self.cajero.post("/api/productos/", self.datos(), format="json").status_code, 403)
        self.assertEqual(self.cajero.patch(f"/api/productos/{producto.pk}/", {"nombre": "X"}, format="json").status_code, 403)
        self.assertEqual(self.cajero.delete(f"/api/productos/{producto.pk}/").status_code, 403)

    def test_el_cajero_no_ve_el_costo(self):
        crear_producto()
        self.assertNotIn("costo", self.cajero.get("/api/productos/").data["results"][0])
        self.assertIn("costo", self.admin.get("/api/productos/").data["results"][0])

    def test_precio_menor_al_costo_es_rechazado_con_su_excepcion(self):
        r = self.admin.post("/api/productos/", self.datos(precio_venta="1.00"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["codigo"], "MargenInvalido")

    def test_validaciones_de_los_campos(self):
        self.assertEqual(self.admin.post("/api/productos/", self.datos(precio_venta="0"), format="json").status_code, 400)
        self.assertEqual(self.admin.post("/api/productos/", self.datos(stock_actual=-1), format="json").status_code, 400)
        self.assertEqual(self.admin.post("/api/productos/", {"nombre": "Solo nombre"}, format="json").status_code, 400)

    def test_codigo_de_barra_duplicado(self):
        self.admin.post("/api/productos/", self.datos(), format="json")
        self.assertEqual(self.admin.post("/api/productos/", self.datos(), format="json").status_code, 400)

    def test_editar_no_permite_cambiar_el_stock(self):
        producto = crear_producto(stock=10)
        r = self.admin.patch(f"/api/productos/{producto.pk}/", {"nombre": "Nuevo nombre", "stock_actual": 999}, format="json")
        self.assertEqual(r.status_code, 200)
        producto.refresh_from_db()
        self.assertEqual(producto.nombre, "Nuevo nombre")
        self.assertEqual(producto.stock_actual, 10)

    def test_put_completo_actualiza(self):
        producto = crear_producto()
        r = self.admin.put(f"/api/productos/{producto.pk}/", self.datos(codigo_barra=producto.codigo_barra), format="json")
        self.assertEqual(r.status_code, 200)

    def test_editar_con_margen_invalido(self):
        producto = crear_producto()
        r = self.admin.patch(f"/api/productos/{producto.pk}/", {"costo": "99.00"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["codigo"], "MargenInvalido")

    def test_eliminar_es_logico(self):
        producto = crear_producto()
        self.assertEqual(self.admin.delete(f"/api/productos/{producto.pk}/").status_code, 204)
        self.assertEqual(self.admin.get("/api/productos/").data["count"], 0)
        self.assertFalse(Producto.objects.get(pk=producto.pk).activo)
        self.assertEqual(self.admin.get(f"/api/productos/{producto.pk}/").status_code, 404)

    def test_paginacion_de_20_en_20(self):
        for _ in range(25):
            crear_producto()
        r = self.admin.get("/api/productos/")
        self.assertEqual((r.data["count"], len(r.data["results"])), (25, 20))
        self.assertEqual(len(self.admin.get("/api/productos/?page=2").data["results"]), 5)

    def test_filtro_por_categoria(self):
        otra = Categoria.objects.create(nombre="Lácteos")
        crear_producto(categoria=self.categoria)
        crear_producto(categoria=otra)
        r = self.admin.get(f"/api/productos/?categoria={otra.pk}")
        self.assertEqual(r.data["count"], 1)


class BuscarApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.api = cliente(crear_usuario("CAJERO"))
        self.arroz = crear_producto("Arroz")

    def test_busca_y_marca_si_vino_de_cache(self):
        primera = self.api.get("/api/productos/buscar/?q=arroz")
        segunda = self.api.get("/api/productos/buscar/?q=arroz")
        self.assertEqual(len(primera.data), 1)
        self.assertEqual(primera["X-Cache"], "MISS")
        self.assertEqual(segunda["X-Cache"], "HIT")

    def test_sin_texto_devuelve_lista_vacia(self):
        self.assertEqual(self.api.get("/api/productos/buscar/").data, [])

    def test_busca_por_codigo_de_barra(self):
        r = self.api.get(f"/api/productos/buscar/?q={self.arroz.codigo_barra}")
        self.assertEqual(r.data[0]["id"], self.arroz.pk)

    def test_crear_un_producto_por_la_api_invalida_la_cache(self):
        admin = cliente(crear_usuario("ADMIN"))
        self.api.get("/api/productos/buscar/?q=arroz")
        with self.captureOnCommitCallbacks(execute=True):
            admin.post("/api/productos/", {
                "codigo_barra": "ARROZ-2", "nombre": "Arroz Extra", "categoria": self.arroz.categoria.pk,
                "precio_venta": "5.00", "costo": "3.00",
            }, format="json")
        r = self.api.get("/api/productos/buscar/?q=arroz")
        self.assertEqual(r["X-Cache"], "MISS")
        self.assertEqual(len(r.data), 2)


class CategoriasYProveedoresApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.admin = cliente(crear_usuario("ADMIN"))
        self.cajero = cliente(crear_usuario("CAJERO"))

    def test_crear_y_eliminar_categoria(self):
        r = self.admin.post("/api/categorias/", {"nombre": "Snacks"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.admin.delete(f"/api/categorias/{r.data['id']}/").status_code, 204)
        self.assertEqual(self.admin.get("/api/categorias/").data["count"], 0)
        self.assertTrue(Categoria.objects.filter(nombre="Snacks", activo=False).exists())

    def test_el_cajero_lee_categorias_pero_no_las_crea(self):
        self.assertEqual(self.cajero.get("/api/categorias/").status_code, 200)
        self.assertEqual(self.cajero.post("/api/categorias/", {"nombre": "X"}, format="json").status_code, 403)

    def test_la_categoria_guarda_quien_la_creo(self):
        r = self.admin.post("/api/categorias/", {"nombre": "Auditada"}, format="json")
        self.assertIsNotNone(Categoria.objects.get(pk=r.data["id"]).creado_por)

    def test_proveedor_con_ruc_valido(self):
        r = self.admin.post("/api/proveedores/", {"nombre": "Distribuidora SAC", "ruc": "20123456789"}, format="json")
        self.assertEqual(r.status_code, 201)

    def test_proveedor_con_ruc_invalido(self):
        r = self.admin.post("/api/proveedores/", {"nombre": "Mala SAC", "ruc": "123"}, format="json")
        self.assertEqual(r.status_code, 400)


class NotificacionesYKardexApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.supervisor = cliente(crear_usuario("SUPERVISOR"))
        self.cajero = cliente(crear_usuario("CAJERO"))
        self.producto = crear_producto(stock=10, minimo=5)
        InventarioService.mover_stock(self.producto, -7, KardexInventario.Tipo.VENTA)  # queda 3: alerta

    def test_lista_las_alertas_sin_leer_y_las_marca_como_leidas(self):
        r = self.cajero.get("/api/notificaciones/?leida=false")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(r.data["results"][0]["producto_nombre"], self.producto.nombre)

        alerta_id = r.data["results"][0]["id"]
        self.assertTrue(self.cajero.post(f"/api/notificaciones/{alerta_id}/leer/").data["leida"])
        self.assertEqual(self.cajero.get("/api/notificaciones/?leida=false").data["count"], 0)
        self.assertEqual(NotificacionStock.objects.filter(leida=True).count(), 1)

    def test_marcar_una_alerta_inexistente(self):
        self.assertEqual(self.cajero.post("/api/notificaciones/999999/leer/").status_code, 404)

    def test_el_kardex_lo_ve_el_supervisor_y_filtra_por_producto(self):
        r = self.supervisor.get(f"/api/kardex/?producto={self.producto.pk}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(r.data["results"][0]["stock_nuevo"], 3)
