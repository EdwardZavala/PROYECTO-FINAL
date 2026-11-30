from django.contrib import admin

from .models import Categoria, KardexInventario, NotificacionStock, Producto, Proveedor


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("codigo_barra", "nombre", "categoria", "precio_venta", "costo", "stock_actual", "stock_minimo", "activo")
    search_fields = ("codigo_barra", "nombre")
    list_filter = ("categoria", "activo")


admin.site.register(Categoria)
admin.site.register(Proveedor)
admin.site.register(KardexInventario)
admin.site.register(NotificacionStock)
