from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from apps.auditoria.forms import (
    AccionCorrectivaForm,
    AuditoriaForm,
    EvidenciaForm,
    HallazgoForm,
)
from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo
from apps.auditoria.services import (
    adjuntar_evidencia_accion,
    crear_accion_correctiva,
    crear_auditoria,
    crear_hallazgo,
    verificar_cierre_accion,
)
from apps.cuentas.decorators import (
    ViolacionSoDError,
    obtener_ip_cliente,
    requerir_roles,
)
from apps.cuentas.models import Rol


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="Auditoria",
    operacion="LISTAR_AUDITORIAS",
)
def auditoria_lista(request):
    auditorias = Auditoria.objects.select_related("id_auditor").all()
    return render(
        request,
        "auditoria/auditoria_lista.html",
        {"auditorias": auditorias, "puede_crear": request.user.es_auditor_interno},
    )


@requerir_roles(
    Rol.AUDITOR_INTERNO,
    entidad="Auditoria",
    operacion="CREAR_AUDITORIA",
)
def auditoria_crear(request):
    form = AuditoriaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            aud = crear_auditoria(datos=form.cleaned_data, actor=request.user, ip=obtener_ip_cliente(request))
            messages.success(request, f"Auditoría {aud.codigo_sim} creada.")
            return redirect("auditoria:auditoria_lista")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "riesgos/form_generico.html",
        {"form": form, "titulo": "Nueva Auditoría Interna", "volver_url": "auditoria:auditoria_lista"},
    )


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="Hallazgo",
    operacion="LISTAR_HALLAZGOS",
)
def hallazgo_lista(request):
    hallazgos = Hallazgo.objects.select_related("auditoria", "control", "escenario", "id_auditor").all()
    return render(
        request,
        "auditoria/hallazgo_lista.html",
        {"hallazgos": hallazgos, "puede_crear": request.user.es_auditor_interno},
    )


@requerir_roles(
    Rol.AUDITOR_INTERNO,
    entidad="Hallazgo",
    operacion="CREAR_HALLAZGO",
)
def hallazgo_crear(request):
    form = HallazgoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            hal = crear_hallazgo(datos=form.cleaned_data, actor=request.user, ip=obtener_ip_cliente(request))
            messages.success(request, f"Hallazgo {hal.codigo_sim} registrado.")
            return redirect("auditoria:hallazgo_lista")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "riesgos/form_generico.html",
        {"form": form, "titulo": "Nuevo Hallazgo de Auditoría", "volver_url": "auditoria:hallazgo_lista"},
    )


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="AccionCorrectiva",
    operacion="LISTAR_ACCIONES",
)
def accion_lista(request):
    acciones = AccionCorrectiva.objects.select_related(
        "id_hallazgo", "id_responsable", "id_verificador"
    ).all()
    if request.user.es_custodio:
        acciones = acciones.filter(id_responsable=request.user)
    return render(
        request,
        "auditoria/accion_lista.html",
        {
            "acciones": acciones,
            "puede_crear": request.user.rol_codigo in (Rol.AUDITOR_INTERNO, Rol.OFICIAL_SEGURIDAD),
            "es_custodio": request.user.es_custodio,
            "es_auditor": request.user.es_auditor_interno,
        },
    )


@requerir_roles(
    Rol.AUDITOR_INTERNO,
    Rol.OFICIAL_SEGURIDAD,
    entidad="AccionCorrectiva",
    operacion="CREAR_ACCION_CORRECTIVA",
)
def accion_crear(request):
    form = AccionCorrectivaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            acc = crear_accion_correctiva(
                datos=form.cleaned_data,
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(request, f"Acción correctiva {acc.codigo_sim} creada.")
            return redirect("auditoria:accion_lista")
        except ViolacionSoDError as exc:
            return render(request, "403.html", {"motivo": str(exc)}, status=403)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "riesgos/form_generico.html",
        {"form": form, "titulo": "Nueva Acción Correctiva", "volver_url": "auditoria:accion_lista"},
    )


@requerir_roles(
    Rol.JEFE_TI_CUSTODIO,
    entidad="AccionCorrectiva",
    operacion="ADJUNTAR_EVIDENCIA",
)
def accion_evidencia(request, pk):
    accion = get_object_or_404(AccionCorrectiva, pk=pk)
    form = EvidenciaForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            adjuntar_evidencia_accion(
                accion=accion,
                archivo_evidencia=form.cleaned_data["evidencia"],
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(
                request,
                f"Evidencia cargada para {accion.codigo_sim}. Estado: PENDIENTE_VERIFICACION.",
            )
            return redirect("auditoria:accion_lista")
        except ViolacionSoDError as exc:
            return render(request, "403.html", {"motivo": str(exc)}, status=403)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "riesgos/form_generico.html",
        {
            "form": form,
            "titulo": f"Adjuntar Evidencia — {accion.codigo_sim}",
            "volver_url": "auditoria:accion_lista",
        },
    )


@requerir_roles(
    Rol.AUDITOR_INTERNO,
    entidad="AccionCorrectiva",
    operacion="VERIFICAR_CIERRE_RN09",
)
def accion_verificar(request, pk):
    accion = get_object_or_404(AccionCorrectiva, pk=pk)
    if request.method == "POST":
        aprobar = request.POST.get("decision") == "aprobar"
        comentario = request.POST.get("comentario", "")
        try:
            verificar_cierre_accion(
                accion=accion,
                aprobar=aprobar,
                comentario=comentario,
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(
                request,
                f"Acción {accion.codigo_sim} actualizada a {accion.estado_acc}.",
            )
        except ViolacionSoDError as exc:
            return render(request, "403.html", {"motivo": str(exc)}, status=403)
        except ValidationError as exc:
            messages.error(request, exc.message if hasattr(exc, "message") else str(exc))
    return redirect("auditoria:accion_lista")
