from decimal import Decimal

from utils.exceptions import (
    AccesoNoAutorizado,
    CajaNoAbierta,
    CajaYaAbierta,
    CajaYaCerrada,
    MontoInvalido,
    RecursoNoEncontrado,
)
from utils.testing import PruebaBase, abrir_caja, crear_usuario

from .models import Caja, MovimientoCaja
from .services import CajaService

INGRESO = MovimientoCaja.Tipo.INGRESO
EGRESO = MovimientoCaja.Tipo.EGRESO


class CajaServiceTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")

    def test_abrir_crea_una_caja_abierta_con_su_saldo_inicial(self):
        caja = CajaService.abrir("Caja 1", "100.50", self.cajero)
        self.assertEqual(caja.estado, Caja.Estado.ABIERTA)
        self.assertEqual(caja.saldo_inicial, Decimal("100.50"))
        self.assertEqual(caja.cajero, self.cajero)
        self.assertEqual(caja.creado_por, self.cajero)

    def test_no_se_pueden_abrir_dos_cajas_a_la_vez(self):
        abrir_caja(self.cajero)
        with self.assertRaises(CajaYaAbierta):
            abrir_caja(self.cajero)

    def test_otro_cajero_si_puede_abrir_su_propia_caja(self):
        abrir_caja(self.cajero)
        abrir_caja(crear_usuario("CAJERO"))
        self.assertEqual(Caja.objects.filter(estado=Caja.Estado.ABIERTA).count(), 2)

    def test_saldo_inicial_invalido(self):
        for valor in (-1, "abc"):
            with self.subTest(valor=valor), self.assertRaises(MontoInvalido):
                CajaService.abrir("Caja", valor, self.cajero)

    def test_caja_abierta_de_sin_caja(self):
        with self.assertRaises(CajaNoAbierta):
            CajaService.caja_abierta_de(self.cajero)

    def test_caja_abierta_de_devuelve_la_caja_del_usuario(self):
        caja = abrir_caja(self.cajero)
        self.assertEqual(CajaService.caja_abierta_de(self.cajero), caja)

    def test_saldo_esperado_es_inicial_mas_ingresos_menos_egresos(self):
        caja = abrir_caja(self.cajero, 100)
        CajaService.registrar_movimiento(caja, INGRESO, "50", "Venta", self.cajero)
        CajaService.registrar_movimiento(caja, EGRESO, "20", "Pago", self.cajero)
        self.assertEqual(CajaService.saldo_esperado(caja), Decimal("130"))

    def test_movimiento_con_monto_invalido(self):
        caja = abrir_caja(self.cajero)
        for monto in (0, -5, "x"):
            with self.subTest(monto=monto), self.assertRaises(MontoInvalido):
                CajaService.registrar_movimiento(caja, INGRESO, monto, "Prueba", self.cajero)

    def test_cerrar_calcula_el_saldo_esperado_y_la_diferencia(self):
        caja = abrir_caja(self.cajero, 100)
        CajaService.registrar_movimiento(caja, INGRESO, "50", "Venta", self.cajero)
        resultado = CajaService.cerrar(caja.pk, "148", self.cajero)

        self.assertEqual(resultado["saldo_esperado"], Decimal("150"))
        self.assertEqual(resultado["diferencia"], Decimal("-2"))  # faltante
        caja.refresh_from_db()
        self.assertEqual(caja.estado, Caja.Estado.CERRADA)
        self.assertEqual(caja.saldo_final, Decimal("150"))
        self.assertIsNotNone(caja.fecha_cierre)

    def test_cerrar_con_sobrante(self):
        caja = abrir_caja(self.cajero, 100)
        self.assertEqual(CajaService.cerrar(caja.pk, "103", self.cajero)["diferencia"], Decimal("3"))

    def test_no_se_cierra_dos_veces(self):
        caja = abrir_caja(self.cajero)
        CajaService.cerrar(caja.pk, "100", self.cajero)
        with self.assertRaises(CajaYaCerrada):
            CajaService.cerrar(caja.pk, "100", self.cajero)

    def test_no_hay_movimientos_en_una_caja_cerrada(self):
        caja = abrir_caja(self.cajero)
        CajaService.cerrar(caja.pk, "100", self.cajero)
        caja.refresh_from_db()
        with self.assertRaises(CajaYaCerrada):
            CajaService.registrar_movimiento(caja, INGRESO, "10", "Tarde", self.cajero)

    def test_monto_contado_negativo(self):
        caja = abrir_caja(self.cajero)
        with self.assertRaises(MontoInvalido):
            CajaService.cerrar(caja.pk, "-1", self.cajero)

    def test_otro_cajero_no_puede_cerrar_la_caja(self):
        caja = abrir_caja(self.cajero)
        with self.assertRaises(AccesoNoAutorizado):
            CajaService.cerrar(caja.pk, "100", crear_usuario("CAJERO"))

    def test_un_supervisor_si_puede_cerrar_una_caja_ajena(self):
        caja = abrir_caja(self.cajero)
        resultado = CajaService.cerrar(caja.pk, "100", crear_usuario("SUPERVISOR"))
        self.assertEqual(resultado["diferencia"], Decimal("0"))

    def test_cerrar_una_caja_inexistente(self):
        with self.assertRaises(RecursoNoEncontrado):
            CajaService.cerrar(999999, "100", self.cajero)

    def test_obtener_una_caja_ajena_esta_prohibido(self):
        caja = abrir_caja(self.cajero)
        with self.assertRaises(AccesoNoAutorizado):
            CajaService.obtener(caja.pk, crear_usuario("CAJERO"))

    def test_agregar_movimiento_a_caja_ajena_esta_prohibido(self):
        caja = abrir_caja(self.cajero)
        with self.assertRaises(AccesoNoAutorizado):
            CajaService.agregar_movimiento(caja.pk, INGRESO, "5", "Intruso", crear_usuario("CAJERO"))

    def test_resumen_separa_ingresos_y_egresos(self):
        caja = abrir_caja(self.cajero, 100)
        CajaService.agregar_movimiento(caja.pk, INGRESO, "40", "Venta", self.cajero)
        CajaService.agregar_movimiento(caja.pk, EGRESO, "15", "Delivery", self.cajero)
        resumen = CajaService.resumen(caja.pk, self.cajero)
        self.assertEqual(resumen["ingresos"], Decimal("40"))
        self.assertEqual(resumen["egresos"], Decimal("15"))
        self.assertEqual(resumen["saldo_esperado"], Decimal("125"))
