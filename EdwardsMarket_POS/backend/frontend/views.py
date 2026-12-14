from django.views.generic import TemplateView


class Pagina(TemplateView):
    """Páginas del POS. Solo entregan el HTML: los datos y la seguridad real
    (JWT + roles) viven en la API REST, que la página consume con fetch()."""
