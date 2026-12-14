from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from utils.api import ManejaErroresDominio, decimales_a_str
from utils.permissions import AdminOSupervisor, rol_de

from .models import Venta
from .serializers import AnularVentaSerializer, VentaCrearSerializer, VentaSerializer
from .services import VentaService
from .strategies import listar_politicas


class VentaViewSet(ManejaErroresDominio, viewsets.ReadOnlyModelViewSet):
    serializer_class = VentaSerializer
    filterset_fields = ["estado", "metodo_pago", "caja"]

    def get_queryset(self):
        consulta = (
            Venta.activos.select_related("cajero")
            .prefetch_related("detalles__producto")
            .order_by("-creado_en")
        )
        usuario = self.request.user
        if rol_de(usuario) in ("ADMIN", "SUPERVISOR"):
            return consulta
        return consulta.filter(cajero=usuario)  # el cajero solo ve sus ventas

    def get_permissions(self):
        if self.action == "anular":
            return [AdminOSupervisor()]
        return [IsAuthenticated()]

    @extend_schema(request=VentaCrearSerializer, responses=VentaSerializer)
    def create(self, request):
        """POST /api/ventas/ — valida caja abierta, aplica la política de descuento,
        descuenta stock y registra el ingreso."""
        datos = VentaCrearSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        venta = VentaService.registrar(datos.validated_data, request.user)
        return Response(VentaSerializer(venta).data, status=201)

    @extend_schema(request=VentaCrearSerializer, responses=dict)
    @action(detail=False, methods=["post"])
    def previsualizar(self, request):
        """Calcula el ticket con descuento sin guardar la venta (carrito del POS)."""
        datos = VentaCrearSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        return Response(decimales_a_str(VentaService.previsualizar(datos.validated_data, request.user)))

    @extend_schema(responses=dict)
    @action(detail=False, methods=["get"])
    def politicas(self, request):
        """Políticas de descuento disponibles."""
        return Response(listar_politicas())

    @extend_schema(request=AnularVentaSerializer, responses=VentaSerializer)
    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        """POST /api/ventas/{id}/anular/ — motivo obligatorio, repone el stock."""
        datos = AnularVentaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        venta = VentaService.anular(pk, datos.validated_data["motivo"], request.user)
        return Response(VentaSerializer(venta).data)
