from django.contrib import admin

from apps.riesgos.models import (
    Amenaza,
    Control,
    EscenarioControl,
    EscenarioRiesgo,
    EvaluacionRiesgo,
    TratamientoRiesgo,
    Vulnerabilidad,
)

admin.site.register(Amenaza)
admin.site.register(Vulnerabilidad)
admin.site.register(Control)
admin.site.register(EscenarioRiesgo)
admin.site.register(EscenarioControl)
admin.site.register(EvaluacionRiesgo)
admin.site.register(TratamientoRiesgo)
