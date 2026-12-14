from django.urls import path
from django.views.generic import TemplateView

from .views import Pagina

urlpatterns = [
    path("", TemplateView.as_view(template_name="frontend/login.html"), name="inicio"),
    path("dashboard/", Pagina.as_view(template_name="frontend/dashboard.html"), name="dashboard"),
    path("pos/", Pagina.as_view(template_name="frontend/pos.html"), name="pos"),
    path("caja/", Pagina.as_view(template_name="frontend/caja.html"), name="caja"),
    path("ventas/", Pagina.as_view(template_name="frontend/ventas.html"), name="ventas"),
    path("inventario/", Pagina.as_view(template_name="frontend/inventario.html"), name="inventario"),
    path("compras/", Pagina.as_view(template_name="frontend/compras.html"), name="compras"),
    path("reportes/", Pagina.as_view(template_name="frontend/reportes.html"), name="reportes"),
]
