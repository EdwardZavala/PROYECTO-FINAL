from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from caja.views import CajaViewSet
from compras.views import CompraViewSet
from inventario.views import (
    CategoriaViewSet,
    KardexViewSet,
    NotificacionViewSet,
    ProductoViewSet,
    ProveedorViewSet,
)
from usuarios.views import LoginView, PerfilView
from ventas.views import VentaViewSet
from ventas.views_reportes import StockCriticoView, UtilidadView, VentasDelDiaView

router = DefaultRouter()
router.register("categorias", CategoriaViewSet, basename="categoria")
router.register("proveedores", ProveedorViewSet, basename="proveedor")
router.register("productos", ProductoViewSet, basename="producto")
router.register("notificaciones", NotificacionViewSet, basename="notificacion")
router.register("kardex", KardexViewSet, basename="kardex")
router.register("cajas", CajaViewSet, basename="caja")
router.register("ventas", VentaViewSet, basename="venta")
router.register("compras", CompraViewSet, basename="compra")

urlpatterns = [
    path("admin/", admin.site.urls),
    # Páginas del POS (HTML + JavaScript que consume la API)
    path("", include("frontend.urls")),
    # Autenticación
    path("api/auth/login/", LoginView.as_view(), name="login"),
    path("api/auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/auth/me/", PerfilView.as_view(), name="perfil"),
    # Reportes
    path("api/reportes/ventas-del-dia/", VentasDelDiaView.as_view(), name="reporte-ventas-dia"),
    path("api/reportes/stock-critico/", StockCriticoView.as_view(), name="reporte-stock-critico"),
    path("api/reportes/utilidad/", UtilidadView.as_view(), name="reporte-utilidad"),
    # Recursos
    path("api/", include(router.urls)),
    # Documentación Swagger
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger"),
]
