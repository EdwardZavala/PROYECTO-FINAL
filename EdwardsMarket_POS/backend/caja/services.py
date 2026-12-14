from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from utils.exceptions import (
    AccesoNoAutorizado,
    CajaNoAbierta,
    CajaYaAbierta,
    CajaYaCerrada,
    MontoInvalido,
    RecursoNoEncontrado,
)

from .models import Caja, MovimientoCaja


def _a_monto(valor):
    try:
        return Decimal(str(valor))
    except (InvalidOperation, ValueError):
        raise MontoInvalido(f"Monto inválido: {valor!r}")


class CajaService:
    @staticmethod
    def caja_abierta_de(usuario):
        caja = Caja.objects.filter(
            cajero=usuario, estado=Caja.Estado.ABIERTA, activo=True
        ).first()
        if caja is None:
            raise CajaNoAbierta("No tienes una caja abierta. Abre una caja antes de vender.")
        return caja

    @staticmethod
    @transaction.atomic
    def abrir(nombre, saldo_inicial, usuario):
        saldo = _a_monto(saldo_inicial)
        if saldo < 0:
            raise MontoInvalido("El saldo inicial no puede ser negativo.")
        ya_abierta = Caja.objects.select_for_update().filter(
            cajero=usuario, estado=Caja.Estado.ABIERTA, activo=True
        ).exists()
        if ya_abierta:
            raise CajaYaAbierta("Ya tienes una caja abierta. Ciérrala antes de abrir otra.")
        return Caja.objects.create(
            nombre=nombre, saldo_inicial=saldo, cajero=usuario, creado_por=usuario
        )

    @staticmethod
    def registrar_movimiento(caja, tipo, monto, concepto, usuario):
        if caja.estado != Caja.Estado.ABIERTA:
            raise CajaYaCerrada("No se pueden registrar movimientos en una caja cerrada.")
        monto = _a_monto(monto)
        if monto <= 0:
            raise MontoInvalido("El monto del movimiento debe ser mayor a cero.")
        return MovimientoCaja.objects.create(
            caja=caja, tipo=tipo, monto=monto, concepto=concepto,
            usuario=usuario, creado_por=usuario,
        )

    @staticmethod
    def saldo_esperado(caja):
        """saldo_inicial + sum(INGRESOS) - sum(EGRESOS)"""
        totales = caja.movimientos.aggregate(
            ingresos=Sum("monto", filter=Q(tipo=MovimientoCaja.Tipo.INGRESO)),
            egresos=Sum("monto", filter=Q(tipo=MovimientoCaja.Tipo.EGRESO)),
        )
        return caja.saldo_inicial + (totales["ingresos"] or 0) - (totales["egresos"] or 0)

    @staticmethod
    @transaction.atomic
    def cerrar(caja_id, monto_contado, usuario):
        caja = Caja.objects.select_for_update().filter(pk=caja_id, activo=True).first()
        if caja is None:
            raise RecursoNoEncontrado(f"La caja {caja_id} no existe.")
        if caja.cajero_id != usuario.id and usuario.rol == "CAJERO":
            raise AccesoNoAutorizado("Solo el cajero dueño de la caja puede cerrarla.")
        if caja.estado == Caja.Estado.CERRADA:
            raise CajaYaCerrada("La caja ya está cerrada.")

        contado = _a_monto(monto_contado)
        if contado < 0:
            raise MontoInvalido("El monto contado no puede ser negativo.")

        esperado = CajaService.saldo_esperado(caja)
        caja.estado = Caja.Estado.CERRADA
        caja.saldo_final = esperado
        caja.fecha_cierre = timezone.now()
        caja.save(update_fields=["estado", "saldo_final", "fecha_cierre", "actualizado_en"])
        return {
            "caja": caja,
            "saldo_esperado": esperado,
            "monto_contado": contado,
            "diferencia": contado - esperado,  # >0 sobrante, <0 faltante
        }

    @staticmethod
    def _es_supervisor(usuario):
        return usuario.is_superuser or usuario.rol in ("ADMIN", "SUPERVISOR")

    @staticmethod
    def obtener(caja_id, usuario):
        caja = Caja.objects.select_related("cajero").filter(pk=caja_id, activo=True).first()
        if caja is None:
            raise RecursoNoEncontrado(f"La caja {caja_id} no existe.")
        if caja.cajero_id != usuario.id and not CajaService._es_supervisor(usuario):
            raise AccesoNoAutorizado("No tienes permiso para ver o modificar esta caja.")
        return caja

    @staticmethod
    def resumen(caja_id, usuario):
        caja = CajaService.obtener(caja_id, usuario)
        totales = caja.movimientos.aggregate(
            ingresos=Sum("monto", filter=Q(tipo=MovimientoCaja.Tipo.INGRESO)),
            egresos=Sum("monto", filter=Q(tipo=MovimientoCaja.Tipo.EGRESO)),
        )
        ingresos = totales["ingresos"] or Decimal("0")
        egresos = totales["egresos"] or Decimal("0")
        return {
            "caja": caja,
            "ingresos": ingresos,
            "egresos": egresos,
            "saldo_esperado": caja.saldo_inicial + ingresos - egresos,
        }

    @staticmethod
    @transaction.atomic
    def agregar_movimiento(caja_id, tipo, monto, concepto, usuario):
        caja = CajaService.obtener(caja_id, usuario)
        return CajaService.registrar_movimiento(caja, tipo, monto, concepto, usuario)
