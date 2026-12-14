from django.contrib.auth import get_user_model

from utils.testing import PruebaBase, cliente, crear_usuario

TODOS = {"ADMIN", "SUPERVISOR", "CAJERO"}
ADMIN_SUPERVISOR = {"ADMIN", "SUPERVISOR"}

# (url, roles que pueden entrar)
MATRIZ = [
    ("/api/productos/", TODOS),
    ("/api/categorias/", TODOS),
    ("/api/ventas/", TODOS),
    ("/api/cajas/", TODOS),
    ("/api/notificaciones/", TODOS),
    ("/api/proveedores/", ADMIN_SUPERVISOR),
    ("/api/kardex/", ADMIN_SUPERVISOR),
    ("/api/reportes/ventas-del-dia/", ADMIN_SUPERVISOR),
    ("/api/reportes/stock-critico/", ADMIN_SUPERVISOR),
    ("/api/compras/", {"ADMIN"}),
    ("/api/reportes/utilidad/", {"ADMIN"}),
]


class AutenticacionTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.usuario = crear_usuario("CAJERO", password="secreto123")

    def test_login_devuelve_tokens_y_el_rol(self):
        r = cliente().post(
            "/api/auth/login/",
            {"username": self.usuario.username, "password": "secreto123"}, format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)
        self.assertIn("refresh", r.data)
        self.assertEqual(r.data["usuario"]["rol"], "CAJERO")

    def test_login_con_clave_incorrecta(self):
        r = cliente().post(
            "/api/auth/login/", {"username": self.usuario.username, "password": "mala"}, format="json"
        )
        self.assertEqual(r.status_code, 401)

    def test_el_token_permite_consultar_el_perfil(self):
        api = cliente()
        acceso = api.post(
            "/api/auth/login/",
            {"username": self.usuario.username, "password": "secreto123"}, format="json",
        ).data["access"]
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {acceso}")
        r = api.get("/api/auth/me/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["username"], self.usuario.username)

    def test_el_refresh_entrega_un_nuevo_access(self):
        api = cliente()
        refresh = api.post(
            "/api/auth/login/",
            {"username": self.usuario.username, "password": "secreto123"}, format="json",
        ).data["refresh"]
        r = api.post("/api/auth/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("access", r.data)

    def test_usuario_inactivo_no_puede_entrar(self):
        self.usuario.is_active = False
        self.usuario.save()
        r = cliente().post(
            "/api/auth/login/",
            {"username": self.usuario.username, "password": "secreto123"}, format="json",
        )
        self.assertEqual(r.status_code, 401)


class PermisosPorRolTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.usuarios = {rol: crear_usuario(rol) for rol in TODOS}

    def test_sin_token_todo_responde_401(self):
        for url, _ in MATRIZ:
            with self.subTest(url=url):
                self.assertEqual(cliente().get(url).status_code, 401)

    def test_cada_rol_solo_entra_donde_le_corresponde(self):
        for url, permitidos in MATRIZ:
            for rol, usuario in self.usuarios.items():
                with self.subTest(url=url, rol=rol):
                    esperado = 200 if rol in permitidos else 403
                    self.assertEqual(cliente(usuario).get(url).status_code, esperado)


class ModeloUsuarioTests(PruebaBase):
    def test_el_superusuario_queda_con_rol_admin(self):
        root = get_user_model().objects.create_superuser(
            username="root", password="x", documento="69999999"
        )
        self.assertEqual(root.rol, "ADMIN")

    def test_el_cajero_es_el_rol_por_defecto(self):
        self.assertEqual(crear_usuario().rol, "CAJERO")
