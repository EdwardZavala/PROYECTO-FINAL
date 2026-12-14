from decimal import Decimal

from caja.services import CajaService
from utils.testing import PruebaBase, abrir_caja, cliente, crear_producto, crear_usuario, vender

from .models import Venta
from .services import VentaService


def cuerpo(producto, cantidad=3, **extra):
    return {"metodo_pago": "EFECTIVO", "items": [{"producto_id": producto.pk, "cantidad": cantidad}], **extra}


class VentasApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.api = cliente(self.cajero)
        self.arroz = crear_producto("Arroz", precio="4.80", costo="3.90", stock=40)

    def test_flujo_completo_apertura_venta_y_consulta(self):
        self.assertEqual(
            self.api.post("/api/cajas/apertura/", {"nombre": "Caja 1", "saldo_inicial": 100}, format="json").status_code, 201)

        r = self.api.post("/api/ventas/", cuerpo(self.arroz, 3), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.data["total"], r.data["igv"], r.data["subtotal"]), ("14.40", "2.20", "12.20"))
        self.assertEqual(r.data["detalles"][0]["producto_nombre"], self.arroz.nombre)
        self.assertEqual(r.data["cajero_nombre"], self.cajero.username)

        self.assertEqual(self.api.get("/api/ventas/").data["count"], 1)
        self.assertEqual(self.api.get(f"/api/ventas/{r.data['id']}/").status_code, 200)

    def test_sin_caja_abierta_responde_409(self):
        r = self.api.post("/api/ventas/", cuerpo(self.arroz), format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "CajaNoAbierta")

    def test_sin_stock_responde_409(self):
        abrir_caja(self.cajero)
        r = self.api.post("/api/ventas/", cuerpo(self.arroz, 41), format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "ProductoSinStock")

    def test_validaciones_de_la_peticion(self):
        abrir_caja(self.cajero)
        casos = [
            {"metodo_pago": "EFECTIVO", "items": []},
            cuerpo(self.arroz, 0),
            cuerpo(self.arroz, 1, metodo_pago="BITCOIN"),
            cuerpo(self.arroz, 1, descuento="5.00"),  # descuento solo con política MANUAL
            {"metodo_pago": "EFECTIVO"},
        ]
        for datos in casos:
            with self.subTest(datos=datos):
                self.assertEqual(self.api.post("/api/ventas/", datos, format="json").status_code, 400)

    def test_sin_metodo_de_pago_responde_con_la_excepcion_de_dominio(self):
        abrir_caja(self.cajero)
        r = self.api.post("/api/ventas/", {"items": [{"producto_id": self.arroz.pk, "cantidad": 1}]}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (400, "MetodoPagoInvalido"))

    def test_el_cajero_no_puede_dar_descuento_manual(self):
        abrir_caja(self.cajero)
        r = self.api.post("/api/ventas/", cuerpo(self.arroz, 1, politica="MANUAL", descuento="1.00"), format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (403, "AccesoNoAutorizado"))

    def test_el_supervisor_si_puede_dar_descuento_manual(self):
        supervisor = crear_usuario("SUPERVISOR")
        abrir_caja(supervisor)
        r = cliente(supervisor).post(
            "/api/ventas/", cuerpo(self.arroz, 2, politica="MANUAL", descuento="1.00"), format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.data["descuento"], r.data["total"]), ("1.00", "8.60"))

    def test_previsualizar_calcula_el_descuento_sin_vender(self):
        caro = crear_producto(precio="10.00", stock=50)
        r = self.api.post(
            "/api/ventas/previsualizar/",
            {"politica": "MONTO", "items": [{"producto_id": caro.pk, "cantidad": 10}]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data["bruto"], r.data["descuento"], r.data["total"]), ("100.00", "5.00", "95.00"))
        self.assertEqual(r.data["politica"], "MONTO")
        self.assertTrue(r.data["items"][0]["stock_suficiente"])
        self.assertEqual(Venta.objects.count(), 0)

    def test_lista_las_politicas_de_descuento(self):
        r = self.api.get("/api/ventas/politicas/")
        self.assertEqual({p["codigo"] for p in r.data}, {"NINGUNA", "VOLUMEN", "MONTO", "MANUAL"})

    def test_cada_cajero_solo_ve_sus_ventas(self):
        otro = crear_usuario("CAJERO")
        abrir_caja(otro)
        ajena = vender(otro, self.arroz, 1)
        abrir_caja(self.cajero)
        vender(self.cajero, self.arroz, 1)

        self.assertEqual(self.api.get("/api/ventas/").data["count"], 1)
        self.assertEqual(self.api.get(f"/api/ventas/{ajena.pk}/").status_code, 404)
        self.assertEqual(cliente(crear_usuario("SUPERVISOR")).get("/api/ventas/").data["count"], 2)

    def test_filtros_por_metodo_y_estado(self):
        abrir_caja(self.cajero)
        vender(self.cajero, self.arroz, 1)
        yape = vender(self.cajero, self.arroz, 1, metodo="YAPE")
        VentaService.anular(yape.pk, "Prueba", crear_usuario("SUPERVISOR"))
        self.assertEqual(self.api.get("/api/ventas/?metodo_pago=YAPE").data["count"], 1)
        self.assertEqual(self.api.get("/api/ventas/?estado=ANULADA").data["count"], 1)
        self.assertEqual(self.api.get("/api/ventas/?estado=COMPLETADA").data["count"], 1)


class AnularVentaApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.supervisor = cliente(crear_usuario("SUPERVISOR"))
        self.arroz = crear_producto(stock=40)
        abrir_caja(self.cajero)
        self.venta = vender(self.cajero, self.arroz, 3)

    def test_el_cajero_no_puede_anular(self):
        r = cliente(self.cajero).post(f"/api/ventas/{self.venta.pk}/anular/", {"motivo": "Quiero"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_el_supervisor_anula_y_se_repone_el_stock(self):
        r = self.supervisor.post(f"/api/ventas/{self.venta.pk}/anular/", {"motivo": "Error"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.data["estado"], r.data["motivo_anulacion"]), ("ANULADA", "Error"))
        self.arroz.refresh_from_db()
        self.assertEqual(self.arroz.stock_actual, 40)

    def test_no_se_anula_dos_veces(self):
        self.supervisor.post(f"/api/ventas/{self.venta.pk}/anular/", {"motivo": "Uno"}, format="json")
        r = self.supervisor.post(f"/api/ventas/{self.venta.pk}/anular/", {"motivo": "Dos"}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (409, "VentaYaAnulada"))

    def test_el_motivo_es_obligatorio(self):
        for datos in ({}, {"motivo": ""}):
            with self.subTest(datos=datos):
                r = self.supervisor.post(f"/api/ventas/{self.venta.pk}/anular/", datos, format="json")
                self.assertEqual(r.status_code, 400)

    def test_anular_una_venta_inexistente(self):
        r = self.supervisor.post("/api/ventas/999999/anular/", {"motivo": "Nada"}, format="json")
        self.assertEqual(r.status_code, 404)


class ReportesApiTests(PruebaBase):
    def setUp(self):
        super().setUp()
        self.cajero = crear_usuario("CAJERO")
        self.supervisor = cliente(crear_usuario("SUPERVISOR"))
        self.admin = cliente(crear_usuario("ADMIN"))
        self.arroz = crear_producto("Arroz", precio="4.80", costo="3.90", stock=40)
        abrir_caja(self.cajero)
        self.v1 = vender(self.cajero, self.arroz, 3)                 # S/ 14.40 en efectivo
        self.v2 = vender(self.cajero, self.arroz, 2, metodo="YAPE")  # S/  9.60 en Yape

    def test_ventas_del_dia(self):
        d = self.supervisor.get("/api/reportes/ventas-del-dia/").data
        self.assertEqual((d["total_vendido"], d["numero_ventas"], d["igv"], d["descuentos"]),
                         ("24.00", 2, "3.66", "0"))
        self.assertEqual([m["metodo_pago"] for m in d["por_metodo_pago"]], ["EFECTIVO", "YAPE"])
        self.assertEqual(d["top_productos"][0]["producto__nombre"], self.arroz.nombre)
        self.assertEqual((d["top_productos"][0]["unidades"], d["top_productos"][0]["monto"]), (5, "24.00"))

    def test_las_ventas_anuladas_no_cuentan(self):
        VentaService.anular(self.v2.pk, "Prueba", self.cajero)
        d = self.supervisor.get("/api/reportes/ventas-del-dia/").data
        self.assertEqual((d["total_vendido"], d["numero_ventas"]), ("14.40", 1))

    def test_un_dia_sin_ventas(self):
        d = self.supervisor.get("/api/reportes/ventas-del-dia/?fecha=2000-01-01").data
        self.assertEqual((d["numero_ventas"], d["top_productos"], d["por_metodo_pago"]), (0, [], []))

    def test_fecha_invalida(self):
        r = self.supervisor.get("/api/reportes/ventas-del-dia/?fecha=ayer")
        self.assertEqual((r.status_code, r.data["codigo"]), (400, "PeriodoInvalido"))

    def test_utilidad_ingresos_netos_menos_costo(self):
        d = self.admin.get("/api/reportes/utilidad/?periodo=hoy").data
        self.assertEqual(d["ventas_brutas"], "24.00")
        self.assertEqual(d["ingresos_netos"], "20.34")  # sin IGV
        self.assertEqual(d["costo_ventas"], "19.50")    # 5 unidades x S/ 3.90
        self.assertEqual(d["utilidad"], "0.84")
        self.assertEqual(len(d["por_dia"]), 1)
        self.assertEqual(d["por_dia"][0]["utilidad"], "0.84")

    def test_todos_los_periodos_son_validos(self):
        for periodo in ("hoy", "semana", "mes", "anio"):
            with self.subTest(periodo=periodo):
                self.assertEqual(self.admin.get(f"/api/reportes/utilidad/?periodo={periodo}").status_code, 200)

    def test_periodo_invalido(self):
        r = self.admin.get("/api/reportes/utilidad/?periodo=siglo")
        self.assertEqual((r.status_code, r.data["codigo"]), (400, "PeriodoInvalido"))

    def test_el_supervisor_no_ve_la_utilidad(self):
        self.assertEqual(self.supervisor.get("/api/reportes/utilidad/").status_code, 403)

    def test_stock_critico_solo_lista_lo_que_esta_en_el_minimo(self):
        critico = crear_producto("Jabón", stock=5, minimo=5)
        r = self.supervisor.get("/api/reportes/stock-critico/")
        self.assertEqual([p["id"] for p in r.data], [critico.pk])
        self.assertEqual(r.data[0]["stock_estado"], "STOCK BAJO")
