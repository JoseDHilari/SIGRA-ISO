from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import get_object_or_404, redirect, render

from apps.activos.models import Activo, CategoriaActivo
from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo
from apps.bitacora.models import BitacoraOperacion
from apps.bitacora.services import registrar_bitacora
from apps.cuentas.decorators import obtener_ip_cliente, requerir_roles
from apps.cuentas.forms import UsuarioCrearForm, UsuarioEditarForm
from apps.cuentas.models import Rol, Usuario
from apps.riesgos.models import Amenaza, Control, EscenarioRiesgo, TratamientoRiesgo, Vulnerabilidad


def login_view(request):
    if request.user.is_authenticated:
        return redirect("cuentas:inicio")

    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            registrar_bitacora(
                usuario=user.username,
                rol=user.rol_codigo,
                ip=obtener_ip_cliente(request),
                entidad="Usuario",
                pk_entidad=user.pk,
                operacion="LOGIN",
                resultado="EXITO",
            )
            return redirect("cuentas:inicio")
        registrar_bitacora(
            usuario=request.POST.get("username", "desconocido"),
            rol="",
            ip=obtener_ip_cliente(request),
            entidad="Usuario",
            pk_entidad="",
            operacion="LOGIN",
            resultado="FALLIDO",
        )
    return render(request, "cuentas/login.html", {"form": form})


@login_required
def logout_view(request):
    if request.method == "POST":
        user = request.user
        registrar_bitacora(
            usuario=user.username,
            rol=user.rol_codigo,
            ip=obtener_ip_cliente(request),
            entidad="Usuario",
            pk_entidad=user.pk,
            operacion="LOGOUT",
            resultado="EXITO",
        )
        logout(request)
    return redirect("cuentas:login")


@login_required
def inicio_view(request):
    puede_ver_bitacora = request.user.es_auditor_interno or request.user.es_admin_sistema
    context = {
        "total_activos": Activo.objects.count(),
        "total_escenarios": EscenarioRiesgo.objects.filter(estado=EscenarioRiesgo.ESTADO_ACTIVO).count(),
        "total_controles": Control.objects.count(),
        "total_auditorias": Auditoria.objects.count(),
        "total_hallazgos_abiertos": Hallazgo.objects.exclude(estado_hal=Hallazgo.ESTADO_CERRADO).count(),
        "total_acciones_pendientes": AccionCorrectiva.objects.exclude(
            estado_acc=AccionCorrectiva.ESTADO_CERRADA_VERIFICADA
        ).count(),
        "tratamientos_pendientes": TratamientoRiesgo.objects.filter(
            estado=TratamientoRiesgo.ESTADO_PENDIENTE
        ).count(),
        "puede_ver_bitacora": puede_ver_bitacora,
        "ultimos_eventos": BitacoraOperacion.objects.all()[:8] if puede_ver_bitacora else [],
    }
    return render(request, "cuentas/inicio.html", context)


@requerir_roles(Rol.ADMINISTRADOR_SISTEMA, entidad="Usuario", operacion="LISTAR_USUARIOS")
def usuario_lista(request):
    usuarios = Usuario.objects.select_related("rol").all()
    return render(request, "cuentas/usuario_lista.html", {"usuarios": usuarios})


@requerir_roles(Rol.ADMINISTRADOR_SISTEMA, entidad="Usuario", operacion="CREAR_USUARIO")
def usuario_crear(request):
    form = UsuarioCrearForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        registrar_bitacora(
            usuario=request.user.username,
            rol=request.user.rol_codigo,
            ip=obtener_ip_cliente(request),
            entidad="Usuario",
            pk_entidad=user.pk,
            operacion="CREAR_USUARIO",
            resultado="EXITO",
            payload_nuevo={"username": user.username, "rol": user.rol_codigo, "area": user.area},
        )
        messages.success(request, f"Usuario {user.username} creado correctamente.")
        return redirect("cuentas:usuario_lista")
    return render(request, "cuentas/usuario_form.html", {"form": form, "titulo": "Nuevo Usuario"})


@requerir_roles(Rol.ADMINISTRADOR_SISTEMA, entidad="Usuario", operacion="EDITAR_USUARIO")
def usuario_editar(request, pk):
    usuario_obj = get_object_or_404(Usuario, pk=pk)
    previo = {"rol": usuario_obj.rol_codigo, "area": usuario_obj.area, "is_active": usuario_obj.is_active}
    form = UsuarioEditarForm(request.POST or None, instance=usuario_obj)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        registrar_bitacora(
            usuario=request.user.username,
            rol=request.user.rol_codigo,
            ip=obtener_ip_cliente(request),
            entidad="Usuario",
            pk_entidad=user.pk,
            operacion="EDITAR_USUARIO",
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={"rol": user.rol_codigo, "area": user.area, "is_active": user.is_active},
        )
        messages.success(request, f"Usuario {user.username} actualizado.")
        return redirect("cuentas:usuario_lista")
    return render(request, "cuentas/usuario_form.html", {"form": form, "titulo": f"Editar {usuario_obj.username}"})


@requerir_roles(Rol.ADMINISTRADOR_SISTEMA, entidad="Catalogo", operacion="GESTIONAR_CATALOGOS")
def catalogos_view(request):
    return render(
        request,
        "cuentas/catalogos.html",
        {
            "categorias": CategoriaActivo.objects.all(),
            "amenazas": Amenaza.objects.all(),
            "vulnerabilidades": Vulnerabilidad.objects.all(),
            "roles": Rol.objects.all(),
        },
    )
