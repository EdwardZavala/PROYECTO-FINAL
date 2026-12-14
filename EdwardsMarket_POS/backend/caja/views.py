from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from utils.api import ManejaErroresDominio, decimales_a_str
from utils.permissions import rol_de

from .models import Caja
from .serializers import (
    AperturaSerializer,
    CajaSerializer,
    CierreSerializer,
    MovimientoCrearSerializer,
    MovimientoSerializer,
)
from .services import CajaService


def _respuesta_resumen(resumen):
    return {
        "caja": CajaSerializer(resumen["caja"]).data,
        **decimales_a_str({k: v for k, v in resumen.items() if k != "caja"}),
    }


class CajaViewSet(ManejaErroresDominio, viewsets.ReadOnlyModelViewSet):
    serializer_class = CajaSerializer
    filterset_fields = ["estado"]

    def get_queryset(self):
        consulta = Caja.activos.select_related("cajero").order_by("-fecha_apertura")
        usuario = self.request.user
        if rol_de(usuario) in ("ADMIN", "SUPERVISOR"):
            return consulta
        return consulta.filter(cajero=usuario)

    @extend_schema(responses=dict)
    @action(detail=False, methods=["get"])
    def actual(self, request):
        """Caja abierta del usuario con su saldo esperado."""
        caja = CajaService.caja_abierta_de(request.user)
        return Response(_respuesta_resumen(CajaService.resumen(caja.pk, request.user)))

    @extend_schema(request=AperturaSerializer, responses=CajaSerializer)
    @action(detail=False, methods=["post"])
    def apertura(self, request):
        """POST /api/cajas/apertura/ — registra el saldo inicial y abre la caja."""
        datos = AperturaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        caja = CajaService.abrir(
            datos.validated_data["nombre"], datos.validated_data["saldo_inicial"], request.user
        )
        return Response(CajaSerializer(caja).data, status=201)

    @extend_schema(request=CierreSerializer, responses=dict)
    @action(detail=True, methods=["post"])
    def cierre(self, request, pk=None):
        """POST /api/cajas/{id}/cierre/ — calcula el saldo esperado y la diferencia."""
        datos = CierreSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        resultado = CajaService.cerrar(pk, datos.validated_data["monto_contado"], request.user)
        return Response(_respuesta_resumen_cierre(resultado))

    @extend_schema(responses=dict)
    @action(detail=True, methods=["get"])
    def resumen(self, request, pk=None):
        return Response(_respuesta_resumen(CajaService.resumen(pk, request.user)))

    @extend_schema(request=MovimientoCrearSerializer, responses=MovimientoSerializer)
    @action(detail=True, methods=["post"])
    def movimientos(self, request, pk=None):
        """Ingreso o egreso manual de caja."""
        datos = MovimientoCrearSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        movimiento = CajaService.agregar_movimiento(
            pk, datos.validated_data["tipo"], datos.validated_data["monto"],
            datos.validated_data["concepto"], request.user,
        )
        return Response(MovimientoSerializer(movimiento).data, status=201)


def _respuesta_resumen_cierre(resultado):
    return {
        "caja": CajaSerializer(resultado["caja"]).data,
        **decimales_a_str({k: v for k, v in resultado.items() if k != "caja"}),
    }
