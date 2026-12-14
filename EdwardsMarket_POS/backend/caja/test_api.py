from utils.testing import PruebaBase, abrir_caja, cliente, crear_usuario


class CajaApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.api = cliente(self.cajero)

    def test_apertura_crea_la_caja(self):
        r = self.api.post("/api/cajas/apertura/", {"nombre": "Caja 1", "saldo_inicial": 100}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["estado"], "ABIERTA")
        self.assertEqual(r.data["saldo_inicial"], "100.00")

    def test_no_se_abre_una_segunda_caja(self):
        abrir_caja(self.cajero)
        r = self.api.post("/api/cajas/apertura/", {"nombre": "Otra", "saldo_inicial": 10}, format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "CajaYaAbierta")

    def test_saldo_inicial_negativo_es_400(self):
        r = self.api.post("/api/cajas/apertura/", {"saldo_inicial": -5}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_actual_sin_caja_abierta(self):
        r = self.api.get("/api/cajas/actual/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "CajaNoAbierta")

    def test_actual_devuelve_el_saldo_esperado(self):
        abrir_caja(self.cajero, 100)
        r = self.api.get("/api/cajas/actual/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["saldo_esperado"], "100.00")
        self.assertEqual(r.data["caja"]["estado"], "ABIERTA")

    def test_movimiento_manual_cambia_el_saldo(self):
        caja = abrir_caja(self.cajero, 100)
        r = self.api.post(
            f"/api/cajas/{caja.pk}/movimientos/",
            {"tipo": "EGRESO", "monto": "15.00", "concepto": "Pago de delivery"}, format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.api.get(f"/api/cajas/{caja.pk}/resumen/").data["saldo_esperado"], "85.00")

    def test_movimiento_con_monto_cero_es_400(self):
        caja = abrir_caja(self.cajero)
        r = self.api.post(
            f"/api/cajas/{caja.pk}/movimientos/",
            {"tipo": "INGRESO", "monto": 0, "concepto": "Nada"}, format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_cierre_informa_la_diferencia(self):
        caja = abrir_caja(self.cajero, 100)
        r = self.api.post(f"/api/cajas/{caja.pk}/cierre/", {"monto_contado": 98}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["saldo_esperado"], "100.00")
        self.assertEqual(r.data["diferencia"], "-2.00")
        self.assertEqual(r.data["caja"]["estado"], "CERRADA")

    def test_no_se_cierra_dos_veces(self):
        caja = abrir_caja(self.cajero)
        self.api.post(f"/api/cajas/{caja.pk}/cierre/", {"monto_contado": 100}, format="json")
        r = self.api.post(f"/api/cajas/{caja.pk}/cierre/", {"monto_contado": 100}, format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "CajaYaCerrada")

    def test_otro_cajero_no_puede_cerrar_ni_ver_la_caja(self):
        caja = abrir_caja(self.cajero)
        intruso = cliente(crear_usuario("CAJERO"))
        self.assertEqual(
            intruso.post(f"/api/cajas/{caja.pk}/cierre/", {"monto_contado": 100}, format="json").status_code, 403)
        self.assertEqual(intruso.get(f"/api/cajas/{caja.pk}/resumen/").status_code, 403)

    def test_el_cajero_solo_lista_sus_cajas_y_el_supervisor_todas(self):
        abrir_caja(self.cajero)
        abrir_caja(crear_usuario("CAJERO"))
        self.assertEqual(self.api.get("/api/cajas/").data["count"], 1)
        self.assertEqual(cliente(crear_usuario("SUPERVISOR")).get("/api/cajas/").data["count"], 2)
