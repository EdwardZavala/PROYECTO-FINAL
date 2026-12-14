from django.test import TestCase


class DocumentacionSwaggerTests(TestCase):
    def test_el_esquema_openapi_documenta_los_endpoints_principales(self):
        r = self.client.get("/api/schema/?format=json")
        self.assertEqual(r.status_code, 200)
        esquema = r.json()
        self.assertEqual(esquema["info"]["title"], "EdwardsMarket POS API")
        rutas = esquema["paths"]
        for ruta in (
            "/api/auth/login/", "/api/productos/", "/api/productos/buscar/", "/api/cajas/apertura/",
            "/api/ventas/", "/api/ventas/{id}/anular/", "/api/compras/",
            "/api/reportes/ventas-del-dia/", "/api/reportes/utilidad/",
        ):
            with self.subTest(ruta=ruta):
                self.assertIn(ruta, rutas)
        self.assertGreaterEqual(len(rutas), 20)

    def test_el_esquema_declara_la_seguridad_jwt(self):
        esquema = self.client.get("/api/schema/?format=json").json()
        self.assertTrue(esquema["components"]["securitySchemes"])

    def test_swagger_ui_carga(self):
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)
