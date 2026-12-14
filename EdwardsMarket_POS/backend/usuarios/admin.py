from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("POS", {"fields": ("documento", "rol")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("POS", {"fields": ("documento", "rol")}),)
    list_display = ("username", "documento", "rol", "is_active")
