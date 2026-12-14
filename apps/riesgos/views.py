from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render

from apps.cuentas.decorators import (
    ViolacionSoDError,
    obtener_ip_cliente,
    requerir_roles,
    respuesta_403_con_bitacora,
)
from apps.cuentas.models import Rol
from apps.riesgos.forms import ControlForm, EscenarioForm, EvaluacionForm, TratamientoForm
from apps.riesgos.models import Control, EscenarioRiesgo, TratamientoRiesgo
from apps.riesgos.services import (
    actualizar_control,
    actualizar_escenario,
    crear_control,
    crear_escenario,
    crear_tratamiento,
    decidir_tratamiento_gerencia,
    registrar_evaluacion,
)


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="EscenarioRiesgo",
    operacion="LISTAR_ESCENARIOS",
)
def escenario_lista(request):
    escenarios = EscenarioRiesgo.objects.select_related(
        "activo", "amenaza", "vulnerabilidad"
    ).prefetch_related("evaluaciones", "controles")
    if request.user.es_custodio:
        escenarios = escenarios.filter(activo__area=request.user.area)
    return render(
        request,
        "riesgos/escenario_lista.html",
        {
            "escenarios": escenarios,
            "puede_editar": request.user.es_oficial_seguridad,
        },
    )


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="EscenarioRiesgo",
    operacion="VER_ESCENARIO",
)
def escenario_detalle(request, pk):
    escenario = get_object_or_404(
        EscenarioRiesgo.objects.select_related("activo", "amenaza", "vulnerabilidad")
        .prefetch_related("evaluaciones", "controles", "tratamientos"),
        pk=pk,
    )
    if request.user.es_custodio and escenario.activo.area != request.user.area:
        return respuesta_403_con_bitacora(
            request,
            entidad="EscenarioRiesgo",
            pk_entidad=str(escenario.pk),
            operacion="VER_ESCENARIO",
            motivo="Restricción RBAC: el Custodio no puede consultar escenarios de áreas ajenas.",
        )
    eval_inh = escenario.evaluaciones.filter(tipo_evaluacion="INHERENTE", vigente=True).first()
    eval_res = escenario.evaluaciones.filter(tipo_evaluacion="RESIDUAL", vigente=True).first()
    return render(
        request,
        "riesgos/escenario_detalle.html",
        {
            "escenario": escenario,
            "eval_inh": eval_inh,
            "eval_res": eval_res,
            "puede_editar": request.user.es_oficial_seguridad,
        },
    )


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    entidad="EscenarioRiesgo",
    operacion="CREAR_ESCENARIO",
)
def escenario_crear(request):
    form = EscenarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            esc = crear_escenario(
                datos=form.cleaned_data,
                controles=form.cleaned_data.get("controles"),
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(request, f"Escenario {esc.codigo_sim} creado.")
            return redirect("riesgos:escenario_detalle", pk=esc.pk)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, str(exc))
    return render(request, "riesgos/form_generico.html", {"form": form, "titulo": "Nuevo Escenario de Riesgo", "volver_url": "riesgos:escenario_lista"})


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    entidad="EscenarioRiesgo",
    operacion="EDITAR_ESCENARIO",
)
def escenario_editar(request, pk):
    escenario = get_object_or_404(EscenarioRiesgo, pk=pk)
    form = EscenarioForm(request.POST or None, instance=escenario)
    if request.method == "POST" and form.is_valid():
        try:
            actualizar_escenario(
                escenario=escenario,
                datos=form.cleaned_data,
                controles=form.cleaned_data.get("controles"),
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(request, f"Escenario {escenario.codigo_sim} actualizado.")
            return redirect("riesgos:escenario_detalle", pk=escenario.pk)
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, str(exc))
    return render(request, "riesgos/form_generico.html", {"form": form, "titulo": f"Editar {escenario.codigo_sim}", "volver_url": "riesgos:escenario_lista"})


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    entidad="EvaluacionRiesgo",
    operacion="REGISTRAR_EVALUACION",
)
def evaluacion_registrar(request, escenario_pk):
    escenario = get_object_or_404(EscenarioRiesgo, pk=escenario_pk)
    form = EvaluacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            ev = registrar_evaluacion(
                escenario=escenario,
                tipo_evaluacion=form.cleaned_data["tipo_evaluacion"],
                probabilidad=form.cleaned_data["probabilidad"],
                impacto=form.cleaned_data["impacto"],
                justificacion=form.cleaned_data["justificacion"],
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(
                request,
                f"Evaluación {ev.tipo_evaluacion} registrada (R={ev.puntaje}, zona {ev.zona}).",
            )
            return redirect("riesgos:escenario_detalle", pk=escenario.pk)
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "riesgos/form_generico.html",
        {
            "form": form,
            "titulo": f"Registrar Evaluación — {escenario.codigo_sim}",
            "volver_url": "riesgos:escenario_lista",
        },
    )


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="Control",
    operacion="LISTAR_CONTROLES",
)
def control_lista(request):
    controles = Control.objects.select_related("responsable").all()
    return render(
        request,
        "riesgos/control_lista.html",
        {"controles": controles, "puede_editar": request.user.es_oficial_seguridad},
    )


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    entidad="Control",
    operacion="CREAR_CONTROL",
)
def control_crear(request):
    form = ControlForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            ctl = crear_control(datos=form.cleaned_data, actor=request.user, ip=obtener_ip_cliente(request))
            messages.success(request, f"Control {ctl.codigo_sim} ({ctl.codigo_anexo_a}) creado.")
            return redirect("riesgos:control_lista")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, "riesgos/form_generico.html", {"form": form, "titulo": "Nuevo Control Anexo A", "volver_url": "riesgos:control_lista"})


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    entidad="Control",
    operacion="EDITAR_CONTROL",
)
def control_editar(request, pk):
    control = get_object_or_404(Control, pk=pk)
    form = ControlForm(request.POST or None, instance=control)
    if request.method == "POST" and form.is_valid():
        try:
            actualizar_control(control=control, datos=form.cleaned_data, actor=request.user, ip=obtener_ip_cliente(request))
            messages.success(request, f"Control {control.codigo_sim} actualizado.")
            return redirect("riesgos:control_lista")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, "riesgos/form_generico.html", {"form": form, "titulo": f"Editar {control.codigo_sim}", "volver_url": "riesgos:control_lista"})


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="TratamientoRiesgo",
    operacion="LISTAR_TRATAMIENTOS",
)
def tratamiento_lista(request):
    tratamientos = TratamientoRiesgo.objects.select_related("escenario", "escenario__activo", "responsable", "aprobado_por").all()
    if request.user.es_custodio:
        tratamientos = tratamientos.filter(escenario__activo__area=request.user.area)
    return render(
        request,
        "riesgos/tratamiento_lista.html",
        {
            "tratamientos": tratamientos,
            "puede_crear": request.user.es_oficial_seguridad,
            "puede_aprobar": request.user.es_gerencia,
        },
    )


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    entidad="TratamientoRiesgo",
    operacion="CREAR_TRATAMIENTO",
)
def tratamiento_crear(request):
    form = TratamientoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        trat = crear_tratamiento(datos=form.cleaned_data, actor=request.user, ip=obtener_ip_cliente(request))
        messages.success(request, f"Tratamiento registrado en estado {trat.estado}.")
        return redirect("riesgos:tratamiento_lista")
    return render(request, "riesgos/form_generico.html", {"form": form, "titulo": "Nuevo Plan de Tratamiento", "volver_url": "riesgos:tratamiento_lista"})


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    entidad="TratamientoRiesgo",
    operacion="DECIDIR_TRATAMIENTO_RN07",
)
def tratamiento_decidir(request, pk):
    tratamiento = get_object_or_404(TratamientoRiesgo, pk=pk)
    if request.method == "POST":
        aprobar = request.POST.get("decision") == "aprobar"
        try:
            decidir_tratamiento_gerencia(
                tratamiento=tratamiento,
                aprobar=aprobar,
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(
                request,
                f"Tratamiento de {tratamiento.escenario.codigo_sim} actualizado a {tratamiento.estado}.",
            )
        except ViolacionSoDError as exc:
            return render(request, "403.html", {"motivo": str(exc)}, status=403)
    return redirect("riesgos:tratamiento_lista")
