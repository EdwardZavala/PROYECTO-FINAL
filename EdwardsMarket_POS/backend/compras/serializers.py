from decimal import Decimal

from rest_framework import serializers

from .models import Compra, DetalleCompra


class DetalleCompraSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = DetalleCompra
        fields = ["id", "producto", "producto_nombre", "cantidad", "costo_unitario", "subtotal"]


class CompraSerializer(serializers.ModelSerializer):
    proveedor_nombre = serializers.CharField(source="proveedor.nombre", read_only=True)
    detalles = DetalleCompraSerializer(many=True, read_only=True)

    class Meta:
        model = Compra
        fields = ["id", "proveedor", "proveedor_nombre", "total", "estado", "creado_en", "detalles"]


class ItemCompraSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField()
    cantidad = serializers.IntegerField(min_value=1)
    costo_unitario = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"))


class CompraCrearSerializer(serializers.Serializer):
    proveedor_id = serializers.IntegerField()
    items = ItemCompraSerializer(many=True, allow_empty=False)
