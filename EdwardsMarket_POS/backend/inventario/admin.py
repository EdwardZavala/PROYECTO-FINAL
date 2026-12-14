from django.contrib import admin

from .models import Categoria, KardexInventario, NotificacionStock, Producto, Proveedor
from .services import ProductoService


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("codigo_barra", "nombre", "categoria", "precio_venta", "costo", "stock_actual", "stock_minimo", "activo")
    search_fields = ("codigo_barra", "nombre")
    list_filter = ("categoria", "activo")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        ProductoService.invalidar_busquedas()  # el admin no pasa por el servicio

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        ProductoService.invalidar_busquedas()


admin.site.register(Categoria)
admin.site.register(Proveedor)
admin.site.register(KardexInventario)
admin.site.register(NotificacionStock)
