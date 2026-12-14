from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction

from caja.models import Caja, MovimientoCaja
from caja.services import CajaService
from inventario.models import KardexInventario, Producto
from inventario.services import InventarioService
from utils.exceptions import (
    AccesoNoAutorizado,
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
from .strategies import CATALOGO, LineaVenta

IGV_TASA = Decimal("0.18")
CENTIMO = Decimal("0.01")


def _dos(valor):
    return Decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)


def _es_supervisor(usuario):
    return usuario.is_superuser or usuario.rol in ("ADMIN", "SUPERVISOR")


class VentaService:
    """Los precios de venta ya incluyen IGV.
    total = bruto - descuento | igv = total - total/1.18 | subtotal = total - igv

    El descuento lo calcula una política (patrón Strategy) que se recibe por parámetro.
    """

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
    def fabricar_politica(data, usuario):
        """Elige la estrategia según el campo 'politica' de la petición."""
        codigo = (data.get("politica") or "NINGUNA").upper()
        clase = CATALOGO.get(codigo)
        if clase is None:
            raise DescuentoInvalido(f"Política de descuento desconocida: {codigo}.")
        if codigo == "MANUAL":
            if not _es_supervisor(usuario):
                raise AccesoNoAutorizado("Solo un ADMIN o SUPERVISOR puede aplicar un descuento manual.")
            try:
                monto = Decimal(str(data.get("descuento", 0)))
            except (InvalidOperation, ValueError):
                raise DescuentoInvalido("El descuento debe ser un número.")
            return clase(monto)
        return clase()

    @staticmethod
    def calcular_totales(lineas, politica):
        bruto = sum((linea.subtotal for linea in lineas), Decimal("0"))
        descuento = _dos(politica.calcular(lineas))
        if descuento < 0 or descuento > bruto:
            raise DescuentoInvalido("El descuento no puede ser negativo ni mayor al total de la venta.")
        total = bruto - descuento
        igv = _dos(total - total / (1 + IGV_TASA))
        return {
            "politica": getattr(politica, "codigo", type(politica).__name__),
            "bruto": bruto,
            "descuento": descuento,
            "igv": igv,
            "subtotal": total - igv,
            "total": total,
        }

    @staticmethod
    def previsualizar(data, usuario, politica=None):
        """Calcula el ticket (con descuento) sin guardar nada. Para el carrito del POS."""
        items = VentaService._normalizar_items(data.get("items"))
        politica = politica or VentaService.fabricar_politica(data, usuario)
        productos = {p.pk: p for p in Producto.activos.filter(pk__in=items.keys())}
        faltantes = set(items) - set(productos)
        if faltantes:
            raise RecursoNoEncontrado(f"Producto(s) no encontrado(s): {sorted(faltantes)}")

        lineas = [
            LineaVenta(pid, productos[pid].nombre, cantidad, productos[pid].precio_venta)
            for pid, cantidad in items.items()
        ]
        resultado = VentaService.calcular_totales(lineas, politica)
        resultado["items"] = [
            {
                "producto_id": l.producto_id, "nombre": l.nombre, "cantidad": l.cantidad,
                "precio_unitario": l.precio_unitario, "subtotal": l.subtotal,
                "stock_disponible": productos[l.producto_id].stock_actual,
                "stock_suficiente": productos[l.producto_id].stock_actual >= l.cantidad,
            }
            for l in lineas
        ]
        return resultado

    @staticmethod
    @transaction.atomic
    def registrar(data, usuario, politica=None):
        metodo = data.get("metodo_pago")
        if metodo not in Venta.Metodo.values:
            raise MetodoPagoInvalido(f"Método de pago inválido. Use uno de: {', '.join(Venta.Metodo.values)}")

        items = VentaService._normalizar_items(data.get("items"))
        politica = politica or VentaService.fabricar_politica(data, usuario)
        caja = CajaService.caja_abierta_de(usuario)
        productos = InventarioService.bloquear_productos(items.keys())

        lineas = []
        for pid, cantidad in items.items():
            producto = productos[pid]
            if producto.stock_actual < cantidad:
                raise ProductoSinStock(
                    f"'{producto.nombre}' no tiene stock suficiente "
                    f"(disponible {producto.stock_actual}, solicitado {cantidad})."
                )
            lineas.append(LineaVenta(pid, producto.nombre, cantidad, producto.precio_venta))

        totales = VentaService.calcular_totales(lineas, politica)

        venta = Venta.objects.create(
            cajero=usuario, caja=caja, subtotal=totales["subtotal"], descuento=totales["descuento"],
            igv=totales["igv"], total=totales["total"], metodo_pago=metodo, creado_por=usuario,
        )
        DetalleVenta.objects.bulk_create([
            DetalleVenta(
                venta=venta, producto=productos[l.producto_id], cantidad=l.cantidad,
                precio_unitario=l.precio_unitario, costo_unitario_historico=productos[l.producto_id].costo,
                subtotal=l.subtotal, creado_por=usuario,
            )
            for l in lineas
        ])
        for l in lineas:
            InventarioService.mover_stock(
                productos[l.producto_id], -l.cantidad, KardexInventario.Tipo.VENTA, venta.pk, usuario
            )

        # Solo el efectivo entra físicamente a la caja
        if metodo == Venta.Metodo.EFECTIVO and totales["total"] > 0:
            CajaService.registrar_movimiento(
                caja, MovimientoCaja.Tipo.INGRESO, totales["total"], f"Venta #{venta.pk}", usuario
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
