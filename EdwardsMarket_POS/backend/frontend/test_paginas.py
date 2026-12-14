from django.test import TestCase

PAGINAS = ["/", "/dashboard/", "/pos/", "/caja/", "/ventas/", "/inventario/", "/compras/", "/reportes/"]


class PaginasTests(TestCase):
    def test_todas_las_paginas_cargan(self):
        for url in PAGINAS:
            with self.subTest(url=url):
                respuesta = self.client.get(url)
                self.assertEqual(respuesta.status_code, 200)

    def test_las_paginas_internas_declaran_los_roles_permitidos(self):
        self.assertContains(self.client.get("/compras/"), 'data-roles="ADMIN"')
        self.assertContains(self.client.get("/reportes/"), 'data-roles="ADMIN,SUPERVISOR"')
