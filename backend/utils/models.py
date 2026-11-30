from django.conf import settings
from django.db import models


class ManagerActivos(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(activo=True)


class ModeloBase(models.Model):
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        related_name="+", on_delete=models.SET_NULL,
    )
    activo = models.BooleanField(default=True, db_index=True)

    objects = models.Manager()   # todos los registros
    activos = ManagerActivos()   # solo activos

    def eliminar(self, usuario=None):
        """Soft delete: nunca se borra físicamente."""
        self.activo = False
        self.save(update_fields=["activo", "actualizado_en"])

    class Meta:
        abstract = True
