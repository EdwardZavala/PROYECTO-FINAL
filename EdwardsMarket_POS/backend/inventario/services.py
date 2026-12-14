import hashlib
import logging

from django.core.cache import cache
from django.db import transaction
from django.db.models import Q

from utils.exceptions import MargenInvalido, ProductoSinStock, RecursoNoEncontrado

from .models import KardexInventario, NotificacionStock, Producto
from .realtime import publicar_evento

logger = logging.getLogger(__name__)

CLAVE_VERSION = "productos:busqueda:version"
TTL_BUSQUEDA = 60 * 60  # 1 hora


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

        # Tiempo real: se publica solo si la transacción se confirma (commit)
        evento = {
            "tipo": "stock_actualizado",
            "producto_id": producto.pk,
            "nombre": producto.nombre,
            "stock_actual": producto.stock_actual,
            "stock_minimo": producto.stock_minimo,
            "stock_estado": producto.stock_estado,
        }
        transaction.on_commit(lambda evento=evento: publicar_evento(evento))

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
        notificacion = NotificacionStock.objects.create(
            producto=producto, tipo_alerta=tipo, mensaje=mensaje, creado_por=usuario
        )
        alerta = {
            "tipo": "alerta_stock",
            "notificacion_id": notificacion.pk,
            "producto_id": producto.pk,
            "alerta": tipo,
            "mensaje": mensaje,
        }
        transaction.on_commit(lambda alerta=alerta: publicar_evento(alerta))
        return notificacion


class ProductoService:
    """Reglas de productos y búsqueda con caché Redis.

    Qué se cachea: la lista de IDs que devuelve cada búsqueda (la consulta costosa con
    ILIKE). Los datos del producto (stock, precio) se leen siempre frescos por clave
    primaria, así que una venta nunca deja stock desactualizado en la pantalla.
    Invalidación: un número de versión en Redis; al crear, editar o eliminar un
    producto la versión sube y todas las búsquedas anteriores quedan obsoletas.
    """

    @staticmethod
    def validar_margen(precio_venta, costo):
        if precio_venta < costo:
            raise MargenInvalido(
                f"El precio de venta ({precio_venta}) no puede ser menor al costo ({costo})."
            )

    # ---------- caché ----------
    @staticmethod
    def _version_busqueda():
        version = cache.get(CLAVE_VERSION)
        if version is None:
            cache.add(CLAVE_VERSION, 1, timeout=None)
            version = cache.get(CLAVE_VERSION) or 1
        return version

    @staticmethod
    def invalidar_busquedas():
        try:
            cache.incr(CLAVE_VERSION)
        except ValueError:  # la clave aún no existe
            cache.set(CLAVE_VERSION, 2, timeout=None)
        except Exception:
            logger.warning("No se pudo invalidar la caché de búsquedas.", exc_info=True)

    @staticmethod
    def _clave_busqueda(texto, limite):
        huella = hashlib.md5(texto.lower().encode("utf-8")).hexdigest()
        return f"productos:buscar:v{ProductoService._version_busqueda()}:{limite}:{huella}"

    # ---------- casos de uso ----------
    @staticmethod
    @transaction.atomic
    def crear(data, usuario):
        ProductoService.validar_margen(data["precio_venta"], data["costo"])
        producto = Producto.objects.create(creado_por=usuario, **data)
        transaction.on_commit(ProductoService.invalidar_busquedas)
        return producto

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
        transaction.on_commit(ProductoService.invalidar_busquedas)
        return producto

    @staticmethod
    @transaction.atomic
    def eliminar(producto_id, usuario):
        producto = Producto.objects.select_for_update().filter(pk=producto_id, activo=True).first()
        if producto is None:
            raise RecursoNoEncontrado(f"El producto {producto_id} no existe.")
        producto.eliminar(usuario)
        transaction.on_commit(ProductoService.invalidar_busquedas)

    @staticmethod
    def buscar_detallado(texto, limite=20):
        """Devuelve (productos, desde_cache). Si Redis falla, consulta la base de datos."""
        texto = (texto or "").strip()
        if not texto:
            return [], False

        try:
            clave = ProductoService._clave_busqueda(texto, limite)
            ids = cache.get(clave)
        except Exception:
            logger.warning("Redis no disponible: se consulta la base de datos.", exc_info=True)
            clave, ids = None, None

        desde_cache = ids is not None
        if ids is None:
            ids = list(
                Producto.activos.filter(Q(codigo_barra__iexact=texto) | Q(nombre__icontains=texto))
                .order_by("nombre")
                .values_list("pk", flat=True)[:limite]
            )
            if clave is not None:
                try:
                    cache.set(clave, ids, TTL_BUSQUEDA)
                except Exception:
                    logger.warning("No se pudo guardar la búsqueda en caché.", exc_info=True)

        frescos = {
            p.pk: p for p in Producto.activos.select_related("categoria").filter(pk__in=ids)
        }
        return [frescos[i] for i in ids if i in frescos], desde_cache

    @staticmethod
    def buscar(texto, limite=20):
        return ProductoService.buscar_detallado(texto, limite)[0]


class NotificacionService:
    @staticmethod
    def marcar_leida(notificacion_id):
        notificacion = NotificacionStock.activos.filter(pk=notificacion_id).first()
        if notificacion is None:
            raise RecursoNoEncontrado(f"La notificación {notificacion_id} no existe.")
        notificacion.leida = True
        notificacion.save(update_fields=["leida", "actualizado_en"])
        return notificacion
