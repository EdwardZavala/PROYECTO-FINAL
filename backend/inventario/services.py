from django.db import transaction

from utils.exceptions import MargenInvalido, ProductoSinStock, RecursoNoEncontrado

from .models import KardexInventario, NotificacionStock, Producto


class InventarioService:
    """Reemplaza a los triggers de SQL Server: stock, kardex y alertas."""

    @staticmethod
    def bloquear_productos(ids, solo_activos=True):
        """Bloquea las filas con select_for_update (ordenadas por id para evitar deadlocks).
        Debe llamarse dentro de una transacción. Devuelve {id: Producto}."""
        ids = {int(i) for i in ids}
        consulta = Producto.objects.select_for_update().filter(pk__in=ids)
        if solo_activos:
            consulta = consulta.filter(activo=True)
        mapa = {p.pk: p for p in consulta.order_by("pk")}
        faltantes = ids - set(mapa)
        if faltantes:
            raise RecursoNoEncontrado(f"Producto(s) no encontrado(s): {sorted(faltantes)}")
        return mapa

    @staticmethod
    def mover_stock(producto, delta, tipo, referencia_id=None, usuario=None):
        """Suma o resta stock, registra el kardex y actualiza las alertas."""
        nuevo = producto.stock_actual + delta
        if nuevo < 0:
            raise ProductoSinStock(
                f"Stock insuficiente de '{producto.nombre}': "
                f"disponible {producto.stock_actual}, solicitado {-delta}"
            )
        KardexInventario.objects.create(
            producto=producto,
            tipo_movimiento=tipo,
            cantidad=abs(delta),
            stock_anterior=producto.stock_actual,
            stock_nuevo=nuevo,
            referencia_id=referencia_id,
            creado_por=usuario,
        )
        producto.stock_actual = nuevo
        producto.save(update_fields=["stock_actual", "actualizado_en"])
        InventarioService.actualizar_alertas(producto, usuario)

    @staticmethod
    def actualizar_alertas(producto, usuario=None):
        """Crea la alerta si el producto está agotado o bajo el mínimo,
        y marca como leídas las alertas que ya no aplican."""
        pendientes = NotificacionStock.objects.filter(producto=producto, leida=False)

        if producto.stock_actual == 0:
            tipo = NotificacionStock.Alerta.SIN_STOCK
            mensaje = f'El producto "{producto.nombre}" se ha agotado (stock = 0).'
        elif producto.stock_actual <= producto.stock_minimo:
            tipo = NotificacionStock.Alerta.STOCK_BAJO
            mensaje = f'El producto "{producto.nombre}" tiene stock bajo ({producto.stock_actual} unidades).'
        else:
            pendientes.update(leida=True)
            return None

        pendientes.exclude(tipo_alerta=tipo).update(leida=True)
        if pendientes.filter(tipo_alerta=tipo).exists():
            return None
        return NotificacionStock.objects.create(
            producto=producto, tipo_alerta=tipo, mensaje=mensaje, creado_por=usuario
        )


class ProductoService:
    @staticmethod
    def validar_margen(precio_venta, costo):
        if precio_venta < costo:
            raise MargenInvalido(
                f"El precio de venta ({precio_venta}) no puede ser menor al costo ({costo})."
            )

    @staticmethod
    @transaction.atomic
    def crear(data, usuario):
        ProductoService.validar_margen(data["precio_venta"], data["costo"])
        return Producto.objects.create(creado_por=usuario, **data)

    @staticmethod
    @transaction.atomic
    def actualizar(producto_id, data, usuario):
        producto = Producto.objects.select_for_update().filter(pk=producto_id, activo=True).first()
        if producto is None:
            raise RecursoNoEncontrado(f"El producto {producto_id} no existe.")
        for campo, valor in data.items():
            setattr(producto, campo, valor)
        ProductoService.validar_margen(producto.precio_venta, producto.costo)
        producto.save()
        return producto
