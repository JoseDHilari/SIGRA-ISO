from django.contrib import admin

from apps.activos.models import Activo, CategoriaActivo


@admin.register(CategoriaActivo)
class CategoriaActivoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre")


@admin.register(Activo)
class ActivoAdmin(admin.ModelAdmin):
    list_display = ("codigo_sim", "nombre", "categoria", "area", "val_c", "val_i", "val_a", "valor_intrinseco")
    list_filter = ("categoria", "area")
    search_fields = ("codigo_sim", "nombre")
