from decimal import Decimal

from rest_framework import serializers

from .models import DetalleVenta, Venta
from .strategies import CATALOGO


class DetalleVentaSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = DetalleVenta
        fields = ["id", "producto", "producto_nombre", "cantidad", "precio_unitario", "subtotal"]


class VentaSerializer(serializers.ModelSerializer):
    cajero_nombre = serializers.CharField(source="cajero.username", read_only=True)
    detalles = DetalleVentaSerializer(many=True, read_only=True)

    class Meta:
        model = Venta
        fields = ["id", "cajero", "cajero_nombre", "caja", "subtotal", "descuento", "igv", "total",
                  "metodo_pago", "estado", "motivo_anulacion", "creado_en", "detalles"]


class ItemVentaSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField()
    cantidad = serializers.IntegerField(min_value=1)


class VentaCrearSerializer(serializers.Serializer):
    metodo_pago = serializers.ChoiceField(choices=Venta.Metodo.choices, required=False)
    politica = serializers.ChoiceField(choices=[(c, c) for c in CATALOGO], default="NINGUNA")
    descuento = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0"), default=Decimal("0"),
        help_text="Solo con politica MANUAL (monto fijo en soles).",
    )
    items = ItemVentaSerializer(many=True, allow_empty=False)

    def validate(self, atributos):
        if atributos["politica"] != "MANUAL" and atributos["descuento"] > 0:
            raise serializers.ValidationError("El campo 'descuento' solo se usa con politica MANUAL.")
        return atributos


class AnularVentaSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=300)
