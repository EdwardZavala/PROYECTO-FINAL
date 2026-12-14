from decimal import Decimal

from rest_framework import serializers

from utils.permissions import rol_de

from .models import Categoria, KardexInventario, NotificacionStock, Producto, Proveedor


class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ["id", "nombre", "descripcion"]


class ProveedorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Proveedor
        fields = ["id", "nombre", "ruc", "contacto", "telefono", "email"]


class ProductoSerializer(serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)
    stock_estado = serializers.CharField(read_only=True)

    class Meta:
        model = Producto
        fields = [
            "id", "codigo_barra", "nombre", "categoria", "categoria_nombre",
            "precio_venta", "costo", "stock_actual", "stock_minimo", "unidad",
            "stock_estado", "activo",
        ]
        read_only_fields = ["activo"]
        extra_kwargs = {
            "precio_venta": {"min_value": Decimal("0.01")},
            "costo": {"min_value": Decimal("0")},
            "stock_actual": {"min_value": 0},
            "stock_minimo": {"min_value": 0},
        }

    def to_representation(self, instance):
        datos = super().to_representation(instance)
        request = self.context.get("request")
        # El cajero no debe ver el costo (revelaría el margen de utilidad)
        if request is not None and rol_de(request.user) == "CAJERO":
            datos.pop("costo", None)
        return datos


class NotificacionSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = NotificacionStock
        fields = ["id", "producto", "producto_nombre", "tipo_alerta", "mensaje", "leida", "creado_en"]


class KardexSerializer(serializers.ModelSerializer):
    class Meta:
        model = KardexInventario
        fields = ["id", "producto", "tipo_movimiento", "cantidad", "stock_anterior",
                  "stock_nuevo", "referencia_id", "creado_en"]
