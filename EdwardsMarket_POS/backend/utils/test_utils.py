from decimal import Decimal

from django.test import SimpleTestCase

from utils.api import decimales_a_str, estado_http
from utils.exceptions import (
    AccesoNoAutorizado,
    AppError,
    CajaNoAbierta,
    MargenInvalido,
    ProductoSinStock,
    RecursoNoEncontrado,
    ReglaNegocioViolada,
)
from utils.permissions import rol_de


class EstadoHttpTests(SimpleTestCase):
    def test_cada_excepcion_de_dominio_tiene_su_codigo(self):
        casos = [
            (RecursoNoEncontrado("x"), 404),
            (AccesoNoAutorizado("x"), 403),
            (CajaNoAbierta("x"), 409),
            (ProductoSinStock("x"), 409),
            (MargenInvalido("x"), 400),
            (ReglaNegocioViolada("x"), 422),
            (AppError("x"), 400),
        ]
        for excepcion, esperado in casos:
            with self.subTest(excepcion=type(excepcion).__name__):
                self.assertEqual(estado_http(excepcion), esperado)

    def test_las_excepciones_heredan_de_apperror(self):
        self.assertTrue(issubclass(ProductoSinStock, ReglaNegocioViolada))
        self.assertTrue(issubclass(ReglaNegocioViolada, AppError))


class DecimalesATextoTests(SimpleTestCase):
    def test_convierte_decimales_anidados(self):
        entrada = {"total": Decimal("10.50"), "items": [{"monto": Decimal("1.20")}], "n": 3}
        self.assertEqual(
            decimales_a_str(entrada),
            {"total": "10.50", "items": [{"monto": "1.20"}], "n": 3},
        )


class RolDeTests(SimpleTestCase):
    def test_el_superusuario_siempre_es_admin(self):
        class Falso:
            is_superuser = True
            rol = "CAJERO"

        self.assertEqual(rol_de(Falso()), "ADMIN")
