from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q

from utils.models import ModeloBase


class Categoria(ModeloBase):
    nombre = models.CharField(max_length=80, unique=True)
    descripcion = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.nombre


class Proveedor(ModeloBase):
    nombre = models.CharField(max_length=150)
    ruc = models.CharField(
        max_length=11, unique=True,
        validators=[RegexValidator(r"^\d{11}$", "El RUC debe tener 11 dígitos")],
    )
    contacto = models.CharField(max_length=100, blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)

    def __str__(self):
        return self.nombre


class Producto(ModeloBase):
    codigo_barra = models.CharField(max_length=50, unique=True)
    nombre = models.CharField(max_length=150)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    precio_venta = models.DecimalField(max_digits=10, decimal_places=2)
    costo = models.DecimalField(max_digits=10, decimal_places=2)
    stock_actual = models.IntegerField(default=0)
    stock_minimo = models.IntegerField(default=5)
    unidad = models.CharField(max_length=30, default="UNIDAD")

    @property
    def stock_estado(self):
        if self.stock_actual == 0:
            return "AGOTADO"
        if self.stock_actual <= self.stock_minimo:
            return "STOCK BAJO"
        return "DISPONIBLE"

    def __str__(self):
        return f"{self.codigo_barra} - {self.nombre}"

    class Meta:
        indexes = [
            models.Index(fields=["nombre"]),
            models.Index(fields=["categoria", "activo"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(stock_actual__gte=0), name="ck_producto_stock_actual"),
            models.CheckConstraint(condition=Q(stock_minimo__gte=0), name="ck_producto_stock_minimo"),
            models.CheckConstraint(condition=Q(precio_venta__gte=F("costo")), name="ck_producto_margen"),
            models.CheckConstraint(condition=Q(precio_venta__gt=0, costo__gte=0), name="ck_producto_precios"),
        ]


class KardexInventario(ModeloBase):
    class Tipo(models.TextChoices):
        VENTA = "VENTA"
        COMPRA = "COMPRA"
        AJUSTE = "AJUSTE"
        ANULACION = "ANULACION"

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="kardex")
    tipo_movimiento = models.CharField(max_length=20, choices=Tipo.choices)
    cantidad = models.IntegerField()
    stock_anterior = models.IntegerField()
    stock_nuevo = models.IntegerField()
    referencia_id = models.IntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["producto", "-creado_en"])]


class NotificacionStock(ModeloBase):
    class Alerta(models.TextChoices):
        STOCK_BAJO = "STOCK_BAJO"
        SIN_STOCK = "SIN_STOCK"

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="notificaciones")
    tipo_alerta = models.CharField(max_length=20, choices=Alerta.choices)
    mensaje = models.CharField(max_length=300)
    leida = models.BooleanField(default=False)
