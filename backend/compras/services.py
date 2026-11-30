from decimal import Decimal, InvalidOperation

from django.db import transaction

from inventario.models import KardexInventario, Proveedor
from inventario.services import InventarioService, ProductoService
from utils.exceptions import CantidadInvalida, MontoInvalido, RecursoNoEncontrado, VentaSinItems

from .models import Compra, DetalleCompra


class CompraService:
    @staticmethod
    def _normalizar(items):
        if not items:
            raise VentaSinItems("La compra debe tener al menos un producto.")
        lineas = []
        for item in items:
            try:
                pid = int(item["producto_id"])
                cantidad = int(item["cantidad"])
                costo = Decimal(str(item["costo_unitario"]))
            except (KeyError, TypeError, ValueError, InvalidOperation):
                raise CantidadInvalida("Cada ítem requiere producto_id, cantidad y costo_unitario válidos.")
            if cantidad <= 0:
                raise CantidadInvalida("La cantidad debe ser mayor a cero.")
            if costo < 0:
                raise MontoInvalido("El costo unitario no puede ser negativo.")
            lineas.append((pid, cantidad, costo))
        return lineas

    @staticmethod
    @transaction.atomic
    def registrar(data, usuario):
        proveedor = Proveedor.objects.filter(pk=data.get("proveedor_id"), activo=True).first()
        if proveedor is None:
            raise RecursoNoEncontrado("El proveedor indicado no existe.")

        lineas = CompraService._normalizar(data.get("items"))
        productos = InventarioService.bloquear_productos([pid for pid, _, _ in lineas])

        total = sum((cant * costo for _, cant, costo in lineas), Decimal("0"))
        compra = Compra.objects.create(proveedor=proveedor, total=total, creado_por=usuario)

        for pid, cantidad, costo in lineas:
            producto = productos[pid]
            DetalleCompra.objects.create(
                compra=compra, producto=producto, cantidad=cantidad,
                costo_unitario=costo, subtotal=cantidad * costo, creado_por=usuario,
            )
            InventarioService.mover_stock(
                producto, cantidad, KardexInventario.Tipo.COMPRA, compra.pk, usuario
            )
            if producto.costo != costo:
                ProductoService.validar_margen(producto.precio_venta, costo)
                producto.costo = costo
                producto.save(update_fields=["costo", "actualizado_en"])
        return compra
