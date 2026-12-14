from decimal import Decimal

from rest_framework import serializers

from .models import Caja, MovimientoCaja


class CajaSerializer(serializers.ModelSerializer):
    cajero_nombre = serializers.CharField(source="cajero.username", read_only=True)

    class Meta:
        model = Caja
        fields = ["id", "nombre", "saldo_inicial", "saldo_final", "fecha_apertura",
                  "fecha_cierre", "cajero", "cajero_nombre", "estado"]


class AperturaSerializer(serializers.Serializer):
    nombre = serializers.CharField(max_length=50, default="Caja principal")
    saldo_inicial = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))


class CierreSerializer(serializers.Serializer):
    monto_contado = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))


class MovimientoCrearSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=MovimientoCaja.Tipo.choices)
    monto = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    concepto = serializers.CharField(max_length=200)


class MovimientoSerializer(serializers.ModelSerializer):
    class Meta:
        model = MovimientoCaja
        fields = ["id", "caja", "tipo", "monto", "concepto", "creado_en"]
