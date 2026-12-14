from django.shortcuts import render

from apps.bitacora.models import BitacoraOperacion
from apps.cuentas.decorators import requerir_roles
from apps.cuentas.models import Rol


@requerir_roles(
    Rol.AUDITOR_INTERNO,
    Rol.ADMINISTRADOR_SISTEMA,
    entidad="BitacoraOperacion",
    operacion="CONSULTAR_BITACORA",
)
def bitacora_lista(request):
    resultado = request.GET.get("resultado", "").strip()
    qs = BitacoraOperacion.objects.all()
    if resultado:
        qs = qs.filter(resultado=resultado)
    return render(
        request,
        "bitacora/bitacora_lista.html",
        {"eventos": qs[:200], "filtro_resultado": resultado},
    )
