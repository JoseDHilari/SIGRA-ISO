from django.contrib import admin

from apps.bitacora.models import BitacoraOperacion


@admin.register(BitacoraOperacion)
class BitacoraOperacionAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "usuario", "rol", "entidad", "pk_entidad", "operacion", "resultado")
    list_filter = ("resultado", "entidad", "operacion", "rol")
    search_fields = ("usuario", "entidad", "pk_entidad", "operacion")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
