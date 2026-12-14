from django.contrib import admin

from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo

admin.site.register(Auditoria)
admin.site.register(Hallazgo)
admin.site.register(AccionCorrectiva)
