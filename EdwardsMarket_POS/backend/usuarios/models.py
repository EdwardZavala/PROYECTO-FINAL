from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        ADMIN = "ADMIN"
        CAJERO = "CAJERO"
        SUPERVISOR = "SUPERVISOR"

    documento = models.CharField(
        max_length=8, unique=True,
        validators=[RegexValidator(r"^\d{8}$", "El DNI debe tener 8 dígitos")],
    )
    rol = models.CharField(max_length=12, choices=Rol.choices, default=Rol.CAJERO)

    REQUIRED_FIELDS = ["documento"]

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.rol = self.Rol.ADMIN
        super().save(*args, **kwargs)
