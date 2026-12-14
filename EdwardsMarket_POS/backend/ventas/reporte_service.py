from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from inventario.models import Producto
from utils.exceptions import PeriodoInvalido

from .models import DetalleVenta, Venta

CERO = Decimal("0")


class ReporteService:
    @staticmethod
    def _fecha(texto):
        if not texto:
            return timezone.localdate()
        try:
            return date.fromisoformat(texto)
        except ValueError:
            raise PeriodoInvalido("Fecha inválida. Use el formato AAAA-MM-DD.")

    @staticmethod
    def _rango(periodo):
        hoy = timezone.localdate()
        if periodo == "hoy":
            return hoy, hoy
        if periodo == "semana":
            return hoy - timedelta(days=6), hoy
        if periodo == "mes":
            return hoy.replace(day=1), hoy
        if periodo == "anio":
            return hoy.replace(month=1, day=1), hoy
        raise PeriodoInvalido("Periodo inválido. Use: hoy, semana, mes o anio.")

    @staticmethod
    def ventas_del_dia(fecha_texto=None):
        fecha = ReporteService._fecha(fecha_texto)
        ventas = Venta.activos.filter(estado=Venta.Estado.COMPLETADA, creado_en__date=fecha)
        resumen = ventas.aggregate(
            total=Sum("total"), cantidad=Count("id"), igv=Sum("igv"), descuentos=Sum("descuento")
        )
        por_metodo = list(
            ventas.values("metodo_pago")
            .annotate(total=Sum("total"), cantidad=Count("id"))
            .order_by("-total")
        )
        top_productos = list(
            DetalleVenta.objects.filter(
                venta__activo=True, venta__estado=Venta.Estado.COMPLETADA, venta__creado_en__date=fecha
            )
            .values("producto__nombre")
            .annotate(unidades=Sum("cantidad"), monto=Sum("subtotal"))
            .order_by("-unidades")[:5]
        )
        return {
            "fecha": fecha.isoformat(),
            "total_vendido": resumen["total"] or CERO,
            "numero_ventas": resumen["cantidad"],
            "igv": resumen["igv"] or CERO,
            "descuentos": resumen["descuentos"] or CERO,
            "por_metodo_pago": por_metodo,
            "top_productos": top_productos,
        }

    @staticmethod
    def stock_critico():
        return (
            Producto.activos.filter(stock_actual__lte=F("stock_minimo"))
            .select_related("categoria")
            .order_by("stock_actual", "nombre")
        )

    @staticmethod
    def utilidad(periodo="mes"):
        """Ingresos netos (sin IGV) vs. costo de lo vendido."""
        desde, hasta = ReporteService._rango(periodo)
        ventas = Venta.activos.filter(
            estado=Venta.Estado.COMPLETADA, creado_en__date__gte=desde, creado_en__date__lte=hasta
        )
        detalles = DetalleVenta.objects.filter(
            venta__activo=True, venta__estado=Venta.Estado.COMPLETADA,
            venta__creado_en__date__gte=desde, venta__creado_en__date__lte=hasta,
        )
        costo_linea = ExpressionWrapper(
            F("cantidad") * F("costo_unitario_historico"),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        )

        totales = ventas.aggregate(bruto=Sum("total"), igv=Sum("igv"), neto=Sum("subtotal"))
        costo_total = detalles.aggregate(costo=Sum(costo_linea))["costo"] or CERO
        neto = totales["neto"] or CERO

        ingresos_dia = {
            r["dia"]: r["neto"]
            for r in ventas.annotate(dia=TruncDate("creado_en")).values("dia")
            .annotate(neto=Sum("subtotal")).order_by("dia")
        }
        costos_dia = {
            r["dia"]: r["costo"]
            for r in detalles.annotate(dia=TruncDate("venta__creado_en")).values("dia")
            .annotate(costo=Sum(costo_linea)).order_by("dia")
        }
        por_dia = []
        for dia in sorted(set(ingresos_dia) | set(costos_dia)):
            ingreso = ingresos_dia.get(dia) or CERO
            costo = costos_dia.get(dia) or CERO
            por_dia.append({
                "fecha": dia.isoformat(), "ingresos": ingreso, "costo": costo, "utilidad": ingreso - costo,
            })

        return {
            "periodo": periodo,
            "desde": desde.isoformat(),
            "hasta": hasta.isoformat(),
            "ventas_brutas": totales["bruto"] or CERO,
            "igv": totales["igv"] or CERO,
            "ingresos_netos": neto,
            "costo_ventas": costo_total,
            "utilidad": neto - costo_total,
            "por_dia": por_dia,
        }
