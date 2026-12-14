from decimal import Decimal

from rest_framework.response import Response

from utils.exceptions import (
    AccesoNoAutorizado,
    AppError,
    CajaNoAbierta,
    CajaYaAbierta,
    CajaYaCerrada,
    CantidadInvalida,
    DescuentoInvalido,
    MargenInvalido,
    MetodoPagoInvalido,
    MontoInvalido,
    MotivoAnulacionRequerido,
    PeriodoInvalido,
    ProductoSinStock,
    RecursoNoEncontrado,
    ReglaNegocioViolada,
    VentaSinItems,
    VentaYaAnulada,
)

# De lo más específico a lo más general
ESTADO_POR_EXCEPCION = [
    (RecursoNoEncontrado, 404),
    (AccesoNoAutorizado, 403),
    (CajaNoAbierta, 409),
    (CajaYaAbierta, 409),
    (CajaYaCerrada, 409),
    (VentaYaAnulada, 409),
    (ProductoSinStock, 409),
    (MargenInvalido, 400),
    (CantidadInvalida, 400),
    (MontoInvalido, 400),
    (DescuentoInvalido, 400),
    (MetodoPagoInvalido, 400),
    (VentaSinItems, 400),
    (MotivoAnulacionRequerido, 400),
    (PeriodoInvalido, 400),
    (ReglaNegocioViolada, 422),
    (AppError, 400),
]


def estado_http(excepcion):
    for clase, estado in ESTADO_POR_EXCEPCION:
        if isinstance(excepcion, clase):
            return estado
    return 400


class ManejaErroresDominio:
    """Mixin para las Views: convierte las excepciones de dominio en respuestas HTTP."""

    def handle_exception(self, exc):
        if isinstance(exc, AppError):
            return Response(
                {"error": str(exc), "codigo": type(exc).__name__},
                status=estado_http(exc),
            )
        return super().handle_exception(exc)


class AuditoriaMixin:
    """Guarda quién crea el registro y hace soft delete en lugar de borrar."""

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user)

    def perform_destroy(self, instance):
        instance.eliminar(self.request.user)


def decimales_a_str(valor):
    """Convierte Decimals a texto (igual que los DecimalField de DRF)."""
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, dict):
        return {k: decimales_a_str(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [decimales_a_str(v) for v in valor]
    return valor
