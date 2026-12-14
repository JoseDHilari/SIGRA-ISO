from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.bitacora.models import BitacoraOperacion


@login_required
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
