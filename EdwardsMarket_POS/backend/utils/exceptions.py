class AppError(Exception):
    """Base de todas las excepciones de la aplicación."""


class ReglaNegocioViolada(AppError):
    pass


class RecursoNoEncontrado(AppError):
    pass


class AccesoNoAutorizado(AppError):
    pass


# --- Caja ---
class CajaNoAbierta(ReglaNegocioViolada):
    pass


class CajaYaAbierta(ReglaNegocioViolada):
    pass


class CajaYaCerrada(ReglaNegocioViolada):
    pass


class MontoInvalido(ReglaNegocioViolada):
    pass


# --- Inventario / productos ---
class ProductoSinStock(ReglaNegocioViolada):
    pass


class MargenInvalido(ReglaNegocioViolada):
    pass


# --- Ventas ---
class VentaSinItems(ReglaNegocioViolada):
    pass


class CantidadInvalida(ReglaNegocioViolada):
    pass


class DescuentoInvalido(ReglaNegocioViolada):
    pass


class MetodoPagoInvalido(ReglaNegocioViolada):
    pass


class VentaYaAnulada(ReglaNegocioViolada):
    pass


class MotivoAnulacionRequerido(ReglaNegocioViolada):
    pass


# --- Reportes ---
class PeriodoInvalido(ReglaNegocioViolada):
    pass
