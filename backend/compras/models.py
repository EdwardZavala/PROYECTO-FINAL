from django.db import models
from django.db.models import Q

from utils.models import ModeloBase


class Compra(ModeloBase):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE"
        COMPLETADA = "COMPLETADA"
        ANULADA = "ANULADA"

    proveedor = models.ForeignKey("inventario.Proveedor", on_delete=models.PROTECT, related_name="compras")
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.COMPLETADA)


class DetalleCompra(ModeloBase):
    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey("inventario.Producto", on_delete=models.PROTECT, related_name="+")
    cantidad = models.PositiveIntegerField()
    costo_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(cantidad__gt=0), name="ck_detalle_compra_cantidad")]
