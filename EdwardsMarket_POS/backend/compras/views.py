from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.response import Response

from utils.api import ManejaErroresDominio
from utils.permissions import SoloAdmin

from .models import Compra
from .serializers import CompraCrearSerializer, CompraSerializer
from .services import CompraService


class CompraViewSet(ManejaErroresDominio, viewsets.ReadOnlyModelViewSet):
    """Las compras son solo para ADMIN: el cajero no puede acceder."""
    serializer_class = CompraSerializer
    permission_classes = [SoloAdmin]
    filterset_fields = ["proveedor", "estado"]

    def get_queryset(self):
        return (
            Compra.activos.select_related("proveedor")
            .prefetch_related("detalles__producto")
            .order_by("-creado_en")
        )

    @extend_schema(request=CompraCrearSerializer, responses=CompraSerializer)
    def create(self, request):
        """POST /api/compras/ — entrada de mercadería: incrementa el stock."""
        datos = CompraCrearSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        compra = CompraService.registrar(datos.validated_data, request.user)
        return Response(CompraSerializer(compra).data, status=201)
