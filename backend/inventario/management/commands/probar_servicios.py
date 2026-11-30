from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from caja.services import CajaService
from compras.services import CompraService
from inventario.models import NotificacionStock, Producto, Proveedor
from utils.exceptions import AppError
from ventas.services import VentaService


class Command(BaseCommand):
    help = "Prueba manual de los servicios. Todo se deshace al final (no deja datos)."

    def paso(self, texto):
        self.stdout.write(f"\n▶ {texto}")

    def esperar_error(self, clase, funcion):
        try:
            funcion()
        except clase as e:
            self.stdout.write(self.style.SUCCESS(f"   ✔ {clase.__name__}: {e}"))
        except AppError as e:
            self.stdout.write(self.style.ERROR(f"   ✘ Se esperaba {clase.__name__} y llegó {type(e).__name__}: {e}"))
        else:
            self.stdout.write(self.style.ERROR(f"   ✘ Se esperaba {clase.__name__} y no hubo error"))

    def handle(self, *args, **options):
        from utils.exceptions import CajaNoAbierta, MotivoAnulacionRequerido, ProductoSinStock

        cajero = get_user_model().objects.get(username="cajero1")
        arroz = Producto.objects.get(codigo_barra="7750151001015")
        agua = Producto.objects.get(codigo_barra="7751271003018")
        proveedor = Proveedor.objects.first()

        with transaction.atomic():
            self.paso("1. Vender sin caja abierta")
            self.esperar_error(CajaNoAbierta, lambda: VentaService.registrar(
                {"metodo_pago": "EFECTIVO", "items": [{"producto_id": arroz.pk, "cantidad": 1}]}, cajero))

            self.paso("2. Abrir caja con S/ 100")
            caja = CajaService.abrir("Caja 1", 100, cajero)
            self.stdout.write(f"   Caja #{caja.pk} abierta, saldo inicial {caja.saldo_inicial}")

            self.paso("3. Vender 3 arroz en efectivo")
            stock_antes = arroz.stock_actual
            venta = VentaService.registrar(
                {"metodo_pago": "EFECTIVO", "items": [{"producto_id": arroz.pk, "cantidad": 3}]}, cajero)
            arroz.refresh_from_db()
            self.stdout.write(f"   Venta #{venta.pk}: subtotal {venta.subtotal} + IGV {venta.igv} = total {venta.total}")
            self.stdout.write(f"   Stock arroz: {stock_antes} -> {arroz.stock_actual}")

            self.paso("4. Vender un producto agotado")
            self.esperar_error(ProductoSinStock, lambda: VentaService.registrar(
                {"metodo_pago": "YAPE", "items": [{"producto_id": agua.pk, "cantidad": 1}]}, cajero))

            self.paso("5. Anular sin motivo y luego con motivo")
            self.esperar_error(MotivoAnulacionRequerido, lambda: VentaService.anular(venta.pk, "", cajero))
            VentaService.anular(venta.pk, "Error de digitación", cajero)
            arroz.refresh_from_db()
            self.stdout.write(f"   Stock arroz repuesto: {arroz.stock_actual}")

            self.paso("6. Comprar 20 unidades de agua (estaba agotada)")
            CompraService.registrar({
                "proveedor_id": proveedor.pk,
                "items": [{"producto_id": agua.pk, "cantidad": 20, "costo_unitario": "0.90"}],
            }, cajero)
            agua.refresh_from_db()
            pendientes = NotificacionStock.objects.filter(producto=agua, leida=False).count()
            self.stdout.write(f"   Stock agua: {agua.stock_actual} | alertas pendientes de agua: {pendientes}")

            self.paso("7. Cerrar caja contando S/ 100")
            r = CajaService.cerrar(caja.pk, Decimal("100"), cajero)
            self.stdout.write(
                f"   Esperado {r['saldo_esperado']} | contado {r['monto_contado']} | diferencia {r['diferencia']}")

            transaction.set_rollback(True)  # deshace todo

        self.stdout.write(self.style.SUCCESS("\nPrueba terminada (datos revertidos)."))
