from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command

from caja.models import Caja
from compras.models import Compra
from utils.testing import PruebaBase
from ventas.models import Venta

from .models import Categoria, NotificacionStock, Producto, Proveedor


def ejecutar(comando):
    salida = StringIO()
    call_command(comando, stdout=salida)
    return salida.getvalue()


class CargarDatosInicialesTests(PruebaBase):
    def test_carga_categorias_productos_proveedor_y_usuarios(self):
        ejecutar("cargar_datos_iniciales")
        self.assertEqual(Categoria.activos.count(), 5)
        self.assertEqual(Producto.activos.count(), 10)
        self.assertEqual(Proveedor.activos.count(), 1)
        usuarios = get_user_model().objects
        self.assertEqual(usuarios.get(username="cajero1").rol, "CAJERO")
        self.assertEqual(usuarios.get(username="supervisor1").rol, "SUPERVISOR")

    def test_es_idempotente(self):
        ejecutar("cargar_datos_iniciales")
        ejecutar("cargar_datos_iniciales")
        self.assertEqual(Producto.objects.count(), 10)
        self.assertEqual(Categoria.objects.count(), 5)
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_genera_alertas_para_los_productos_agotados_o_bajos(self):
        ejecutar("cargar_datos_iniciales")
        self.assertEqual(NotificacionStock.objects.filter(leida=False).count(), 2)

    def test_las_credenciales_de_prueba_funcionan(self):
        ejecutar("cargar_datos_iniciales")
        self.assertTrue(get_user_model().objects.get(username="cajero1").check_password("cajero123"))

    def test_los_superusuarios_pasan_a_admin(self):
        root = get_user_model().objects.create_superuser(username="root", password="x", documento="69999998")
        get_user_model().objects.filter(pk=root.pk).update(rol="CAJERO")
        ejecutar("cargar_datos_iniciales")
        root.refresh_from_db()
        self.assertEqual(root.rol, "ADMIN")


class ProbarServiciosTests(PruebaBase):
    """El comando de demostración recorre todo el flujo y debe terminar sin ningún paso fallido."""

    def test_el_recorrido_completo_funciona_y_no_deja_datos(self):
        ejecutar("cargar_datos_iniciales")
        salida = ejecutar("probar_servicios")
        self.assertNotIn("✘", salida)
        self.assertIn("Prueba terminada", salida)
        self.assertEqual(Venta.objects.count(), 0)
        self.assertEqual(Caja.objects.count(), 0)
        self.assertEqual(Compra.objects.count(), 0)
