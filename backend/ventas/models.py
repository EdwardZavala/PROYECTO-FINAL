from django.conf import settings
from django.db import models
from django.db.models import Q

from utils.models import ModeloBase


class Venta(ModeloBase):
    class Metodo(models.TextChoices):
        EFECTIVO = "EFECTIVO"
        TARJETA = "TARJETA"
        YAPE = "YAPE"
        PLIN = "PLIN"
        TRANSFERENCIA = "TRANSFERENCIA"

    class Estado(models.TextChoices):
        COMPLETADA = "COMPLETADA"
        ANULADA = "ANULADA"

    cajero = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ventas")
    caja = models.ForeignKey("caja.Caja", on_delete=models.PROTECT, related_name="ventas")
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    descuento = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igv = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    metodo_pago = models.CharField(max_length=20, choices=Metodo.choices)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.COMPLETADA)
    motivo_anulacion = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["caja", "estado", "creado_en"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal__gte=0, descuento__gte=0, igv__gte=0, total__gte=0),
                name="ck_venta_montos",
            ),
            models.CheckConstraint(
                condition=Q(estado="COMPLETADA") | (Q(estado="ANULADA") & ~Q(motivo_anulacion="")),
                name="ck_venta_anulacion_motivo",
            ),
        ]


class DetalleVenta(ModeloBase):
    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey("inventario.Producto", on_delete=models.PROTECT, related_name="+")
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    costo_unitario_historico = models.DecimalField(max_digits=10, decimal_places=2)
    descuento_linea = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_detalle_venta_cantidad")]
