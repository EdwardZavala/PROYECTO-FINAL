from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from utils.api import AuditoriaMixin, ManejaErroresDominio
from utils.permissions import AdminOSupervisor, LecturaTodosEscrituraRoles

from .models import Categoria, KardexInventario, NotificacionStock, Producto, Proveedor
from .serializers import (
    CategoriaSerializer,
    KardexSerializer,
    NotificacionSerializer,
    ProductoSerializer,
    ProveedorSerializer,
)
from .services import NotificacionService, ProductoService


class CategoriaViewSet(ManejaErroresDominio, LecturaTodosEscrituraRoles, AuditoriaMixin, viewsets.ModelViewSet):
    serializer_class = CategoriaSerializer
    queryset = Categoria.activos.order_by("nombre")


class ProveedorViewSet(ManejaErroresDominio, AuditoriaMixin, viewsets.ModelViewSet):
    serializer_class = ProveedorSerializer
    permission_classes = [AdminOSupervisor]
    queryset = Proveedor.activos.order_by("nombre")


class ProductoViewSet(ManejaErroresDominio, LecturaTodosEscrituraRoles, AuditoriaMixin, viewsets.ModelViewSet):
    serializer_class = ProductoSerializer
    filterset_fields = ["categoria"]

    def get_queryset(self):
        return Producto.activos.select_related("categoria").order_by("nombre")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        producto = ProductoService.crear(dict(serializer.validated_data), request.user)
        return Response(self.get_serializer(producto).data, status=201)

    def update(self, request, *args, **kwargs):
        parcial = kwargs.pop("partial", False)
        producto = self.get_object()
        serializer = self.get_serializer(producto, data=request.data, partial=parcial)
        serializer.is_valid(raise_exception=True)
        # El stock solo cambia con ventas, compras o ajustes (kardex), nunca editando el producto
        datos = {k: v for k, v in serializer.validated_data.items() if k != "stock_actual"}
        producto = ProductoService.actualizar(producto.pk, datos, request.user)
        return Response(self.get_serializer(producto).data)

    @extend_schema(responses=ProductoSerializer(many=True))
    @action(detail=False, methods=["get"])
    def buscar(self, request):
        """GET /api/productos/buscar/?q=  (nombre o código de barra)"""
        productos, desde_cache = ProductoService.buscar_detallado(request.query_params.get("q"))
        respuesta = Response(self.get_serializer(productos, many=True).data)
        respuesta["X-Cache"] = "HIT" if desde_cache else "MISS"
        return respuesta

    def perform_destroy(self, instance):
        ProductoService.eliminar(instance.pk, self.request.user)


class NotificacionViewSet(ManejaErroresDominio, viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificacionSerializer
    filterset_fields = ["leida", "tipo_alerta"]

    def get_queryset(self):
        return NotificacionStock.activos.select_related("producto").order_by("-creado_en")

    @extend_schema(request=None, responses=NotificacionSerializer)
    @action(detail=True, methods=["post"], url_path="leer")
    def leer(self, request, pk=None):
        notificacion = NotificacionService.marcar_leida(pk)
        return Response(self.get_serializer(notificacion).data)


class KardexViewSet(ManejaErroresDominio, viewsets.ReadOnlyModelViewSet):
    serializer_class = KardexSerializer
    permission_classes = [AdminOSupervisor]
    filterset_fields = ["producto", "tipo_movimiento"]

    def get_queryset(self):
        return KardexInventario.activos.order_by("-creado_en")
