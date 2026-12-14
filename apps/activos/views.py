from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render

from apps.activos.forms import ActivoForm
from apps.activos.models import Activo
from apps.activos.services import actualizar_activo, crear_activo
from apps.cuentas.decorators import (
    obtener_ip_cliente,
    requerir_roles,
    respuesta_403_con_bitacora,
)
from apps.cuentas.models import Rol


@requerir_roles(
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
    entidad="Activo",
    operacion="LISTAR_ACTIVOS",
)
def activo_lista(request):
    activos = Activo.objects.select_related("categoria", "custodio").all()
    if request.user.es_custodio:
        activos = activos.filter(area=request.user.area)
    puede_editar = request.user.rol_codigo in (Rol.OFICIAL_SEGURIDAD, Rol.JEFE_TI_CUSTODIO)
    return render(
        request,
        "activos/activo_lista.html",
        {"activos": activos, "puede_editar": puede_editar},
    )


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    Rol.JEFE_TI_CUSTODIO,
    entidad="Activo",
    operacion="CREAR_ACTIVO",
)
def activo_crear(request):
    form = ActivoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        datos = dict(form.cleaned_data)
        if request.user.es_custodio:
            datos["custodio"] = request.user
        try:
            activo = crear_activo(datos=datos, actor=request.user, ip=obtener_ip_cliente(request))
            messages.success(request, f"Activo {activo.codigo_sim} registrado (V={activo.valor_intrinseco}).")
            return redirect("activos:lista")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(request, "activos/activo_form.html", {"form": form, "titulo": "Nuevo Activo C-I-A"})


@requerir_roles(
    Rol.OFICIAL_SEGURIDAD,
    Rol.JEFE_TI_CUSTODIO,
    entidad="Activo",
    operacion="EDITAR_ACTIVO",
)
def activo_editar(request, pk):
    activo = get_object_or_404(Activo, pk=pk)
    if request.user.es_custodio and activo.custodio_id != request.user.id:
        return respuesta_403_con_bitacora(
            request,
            entidad="Activo",
            pk_entidad=str(activo.pk),
            operacion="EDITAR_ACTIVO",
            motivo="Un Custodio solo puede editar activos bajo su propia custodia.",
        )

    form = ActivoForm(request.POST or None, instance=activo)
    if request.method == "POST" and form.is_valid():
        try:
            actualizar_activo(
                activo=activo,
                datos=form.cleaned_data,
                actor=request.user,
                ip=obtener_ip_cliente(request),
            )
            messages.success(request, f"Activo {activo.codigo_sim} actualizado.")
            return redirect("activos:lista")
        except ValidationError as exc:
            form.add_error(None, exc)
    return render(
        request,
        "activos/activo_form.html",
        {"form": form, "titulo": f"Editar {activo.codigo_sim}"},
    )
