from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from apps.cuentas.models import Rol, Usuario


@admin.register(Rol)
class RolAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre")
    search_fields = ("codigo", "nombre")


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "email", "rol", "area", "is_active", "is_staff")
    list_filter = ("rol", "area", "is_active")
    fieldsets = UserAdmin.fieldsets + (
        ("SIGRA-ISO", {"fields": ("rol", "area")}),
    )
