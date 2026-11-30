class AppError(Exception):
    """Base de todas las excepciones de la aplicación."""


class ReglaNegocioViolada(AppError):
    pass


class RecursoNoEncontrado(AppError):
    pass


class AccesoNoAutorizado(AppError):
    pass


class CajaNoAbierta(ReglaNegocioViolada):
    pass


class CajaYaAbierta(ReglaNegocioViolada):
    pass


class ProductoSinStock(ReglaNegocioViolada):
    pass


class MargenInvalido(ReglaNegocioViolada):
    pass


class VentaYaAnulada(ReglaNegocioViolada):
    pass


class MotivoAnulacionRequerido(ReglaNegocioViolada):
    pass
