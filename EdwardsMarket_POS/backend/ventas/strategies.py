"""Patrón Strategy: políticas de descuento intercambiables.

Este módulo es Python puro (no importa Django): se puede probar sin base de datos.
VentaService recibe una política y la usa sin saber cuál es.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol, Sequence

CENTIMO = Decimal("0.01")


def _redondear(valor):
    return Decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineaVenta:
    producto_id: int
    nombre: str
    cantidad: int
    precio_unitario: Decimal

    @property
    def subtotal(self):
        return _redondear(self.precio_unitario * self.cantidad)


class PoliticaDescuento(Protocol):
    codigo: str
    descripcion: str

    def calcular(self, lineas: Sequence[LineaVenta]) -> Decimal:
        """Devuelve el descuento total (en soles) para las líneas de la venta."""
        ...


class SinDescuento:
    codigo = "NINGUNA"
    descripcion = "Sin descuento"

    def calcular(self, lineas):
        return _redondear(0)


class DescuentoPorVolumen:
    """5% sobre cada línea en la que se lleven 12 o más unidades del mismo producto."""
    codigo = "VOLUMEN"
    descripcion = "5% en las líneas con 12 o más unidades"
    UMBRAL_UNIDADES = 12
    PORCENTAJE = Decimal("0.05")

    def calcular(self, lineas):
        total = sum(
            (l.subtotal * self.PORCENTAJE for l in lineas if l.cantidad >= self.UMBRAL_UNIDADES),
            Decimal("0"),
        )
        return _redondear(total)


class DescuentoPorMonto:
    """10% si la compra llega a S/ 200 y 5% si llega a S/ 100."""
    codigo = "MONTO"
    descripcion = "5% desde S/ 100 y 10% desde S/ 200 de compra"
    TRAMOS = ((Decimal("200"), Decimal("0.10")), (Decimal("100"), Decimal("0.05")))

    def calcular(self, lineas):
        bruto = sum((l.subtotal for l in lineas), Decimal("0"))
        for minimo, porcentaje in self.TRAMOS:
            if bruto >= minimo:
                return _redondear(bruto * porcentaje)
        return _redondear(0)


class DescuentoManual:
    """Monto fijo definido por un ADMIN o SUPERVISOR (precio especial)."""
    codigo = "MANUAL"
    descripcion = "Monto fijo autorizado por un supervisor"

    def __init__(self, monto):
        self.monto = Decimal(monto)

    def calcular(self, lineas):
        return _redondear(self.monto)


CATALOGO = {
    clase.codigo: clase
    for clase in (SinDescuento, DescuentoPorVolumen, DescuentoPorMonto, DescuentoManual)
}


def listar_politicas():
    return [{"codigo": c.codigo, "descripcion": c.descripcion} for c in CATALOGO.values()]
