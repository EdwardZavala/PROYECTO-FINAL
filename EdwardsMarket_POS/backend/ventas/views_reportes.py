from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from inventario.serializers import ProductoSerializer
from utils.api import ManejaErroresDominio, decimales_a_str
from utils.permissions import AdminOSupervisor, SoloAdmin

from .reporte_service import ReporteService


class VentasDelDiaView(ManejaErroresDominio, APIView):
    permission_classes = [AdminOSupervisor]

    @extend_schema(parameters=[OpenApiParameter("fecha", str, description="AAAA-MM-DD (por defecto hoy)")],
                   responses=dict)
    def get(self, request):
        return Response(decimales_a_str(ReporteService.ventas_del_dia(request.query_params.get("fecha"))))


class StockCriticoView(ManejaErroresDominio, APIView):
    permission_classes = [AdminOSupervisor]

    @extend_schema(responses=ProductoSerializer(many=True))
    def get(self, request):
        productos = ReporteService.stock_critico()
        return Response(ProductoSerializer(productos, many=True, context={"request": request}).data)


class UtilidadView(ManejaErroresDominio, APIView):
    permission_classes = [SoloAdmin]  # el cajero y el supervisor no ven la utilidad

    @extend_schema(parameters=[OpenApiParameter("periodo", str, description="hoy | semana | mes | anio")],
                   responses=dict)
    def get(self, request):
        periodo = request.query_params.get("periodo", "mes")
        return Response(decimales_a_str(ReporteService.utilidad(periodo)))
