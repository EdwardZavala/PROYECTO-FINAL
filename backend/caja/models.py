from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from utils.models import ModeloBase


class Caja(ModeloBase):
    class Estado(models.TextChoices):
        ABIERTA = "ABIERTA"
        CERRADA = "CERRADA"

    nombre = models.CharField(max_length=50)
    saldo_inicial = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    saldo_final = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    fecha_apertura = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    cajero = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cajas")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ABIERTA)

    def __str__(self):
        return f"{self.nombre} ({self.estado})"

    class Meta:
        indexes = [models.Index(fields=["cajero", "estado"])]
        constraints = [
            models.CheckConstraint(condition=Q(saldo_inicial__gte=0), name="ck_caja_saldo_inicial"),
        ]


class MovimientoCaja(ModeloBase):
    class Tipo(models.TextChoices):
        INGRESO = "INGRESO"
        EGRESO = "EGRESO"

    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    monto = models.DecimalField(max_digits=12, decimal_places=2)
    concepto = models.CharField(max_length=200)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(monto__gt=0), name="ck_movimiento_monto")]
