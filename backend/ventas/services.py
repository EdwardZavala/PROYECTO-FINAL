from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction

from caja.models import Caja, MovimientoCaja
from caja.services import CajaService
from inventario.models import KardexInventario
from inventario.services import InventarioService
from utils.exceptions import (
    CantidadInvalida,
    DescuentoInvalido,
    MetodoPagoInvalido,
    MotivoAnulacionRequerido,
    ProductoSinStock,
    RecursoNoEncontrado,
    VentaSinItems,
    VentaYaAnulada,
)

from .models import DetalleVenta, Venta

IGV_TASA = Decimal("0.18")
CENTIMO = Decimal("0.01")


def _dos_decimales(valor):
    return Decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)


class VentaService:
    """Los precios de venta ya incluyen IGV.
    total = bruto - descuento | igv = total - total/1.18 | subtotal = total - igv"""

    @staticmethod
    def _normalizar_items(items):
        if not items:
            raise VentaSinItems("La venta debe tener al menos un producto.")
        acumulado = {}
        for item in items:
            try:
                pid = int(item["producto_id"])
                cantidad = int(item["cantidad"])
            except (KeyError, TypeError, ValueError):
                raise CantidadInvalida("Cada ítem requiere producto_id y cantidad numéricos.")
            if cantidad <= 0:
                raise CantidadInvalida("La cantidad debe ser mayor a cero.")
            acumulado[pid] = acumulado.get(pid, 0) + cantidad
        return acumulado

    @staticmethod
    @transaction.atomic
    def registrar(data, usuario):
        metodo = data.get("metodo_pago")
        if metodo not in Venta.Metodo.values:
            raise MetodoPagoInvalido(f"Método de pago inválido. Use uno de: {', '.join(Venta.Metodo.values)}")

        items = VentaService._normalizar_items(data.get("items"))
        caja = CajaService.caja_abierta_de(usuario)
        productos = InventarioService.bloquear_productos(items.keys())

        bruto = Decimal("0")
        lineas = []
        for pid, cantidad in items.items():
            producto = productos[pid]
            if producto.stock_actual < cantidad:
                raise ProductoSinStock(
                    f"'{producto.nombre}' no tiene stock suficiente "
                    f"(disponible {producto.stock_actual}, solicitado {cantidad})."
                )
            subtotal_linea = _dos_decimales(producto.precio_venta * cantidad)
            bruto += subtotal_linea
            lineas.append((producto, cantidad, subtotal_linea))

        try:
            descuento = _dos_decimales(Decimal(str(data.get("descuento", 0))))
        except (InvalidOperation, ValueError):
            raise DescuentoInvalido("El descuento debe ser un número.")
        if descuento < 0 or descuento > bruto:
            raise DescuentoInvalido("El descuento no puede ser negativo ni mayor al total de la venta.")

        total = bruto - descuento
        igv = _dos_decimales(total - total / (1 + IGV_TASA))
        subtotal = total - igv

        venta = Venta.objects.create(
            cajero=usuario, caja=caja, subtotal=subtotal, descuento=descuento,
            igv=igv, total=total, metodo_pago=metodo, creado_por=usuario,
        )
        DetalleVenta.objects.bulk_create([
            DetalleVenta(
                venta=venta, producto=p, cantidad=cant, precio_unitario=p.precio_venta,
                costo_unitario_historico=p.costo, subtotal=sub, creado_por=usuario,
            )
            for p, cant, sub in lineas
        ])
        for producto, cantidad, _ in lineas:
            InventarioService.mover_stock(
                producto, -cantidad, KardexInventario.Tipo.VENTA, venta.pk, usuario
            )

        # Solo el efectivo entra físicamente a la caja
        if metodo == Venta.Metodo.EFECTIVO and total > 0:
            CajaService.registrar_movimiento(
                caja, MovimientoCaja.Tipo.INGRESO, total, f"Venta #{venta.pk}", usuario
            )
        return venta

    @staticmethod
    @transaction.atomic
    def anular(venta_id, motivo, usuario):
        venta = Venta.objects.select_for_update().filter(pk=venta_id, activo=True).first()
        if venta is None:
            raise RecursoNoEncontrado(f"La venta {venta_id} no existe.")
        if venta.estado == Venta.Estado.ANULADA:
            raise VentaYaAnulada(f"La venta #{venta.pk} ya fue anulada.")
        motivo = (motivo or "").strip()
        if not motivo:
            raise MotivoAnulacionRequerido("Debe indicar el motivo de la anulación.")

        detalles = list(venta.detalles.all())
        productos = InventarioService.bloquear_productos(
            [d.producto_id for d in detalles], solo_activos=False
        )
        for d in detalles:
            InventarioService.mover_stock(
                productos[d.producto_id], d.cantidad,
                KardexInventario.Tipo.ANULACION, venta.pk, usuario,
            )

        venta.estado = Venta.Estado.ANULADA
        venta.motivo_anulacion = motivo[:300]
        venta.save(update_fields=["estado", "motivo_anulacion", "actualizado_en"])

        caja = venta.caja
        if venta.metodo_pago == Venta.Metodo.EFECTIVO and caja.estado == Caja.Estado.ABIERTA:
            CajaService.registrar_movimiento(
                caja, MovimientoCaja.Tipo.EGRESO, venta.total,
                f"Anulación venta #{venta.pk}", usuario,
            )
        return venta
