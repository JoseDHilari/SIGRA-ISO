"""
Decoradores y utilidades RBAC / SoD en servidor (HTTP 403 + bitácora fuera de rollback).
"""
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponseForbidden
from django.shortcuts import render

from apps.bitacora.services import registrar_bloqueo_403


def obtener_ip_cliente(request: HttpRequest) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "127.0.0.1")


def respuesta_403_con_bitacora(
    request: HttpRequest,
    *,
    entidad: str,
    operacion: str,
    motivo: str,
    pk_entidad: str = "",
    detalle: dict | None = None,
) -> HttpResponseForbidden:
    """
    RN12: Registra el evento BLOQUEADO_HTTP_403 fuera de cualquier transacción revertida
    y devuelve una respuesta HTTP 403.
    """
    user = request.user
    username = user.username if user.is_authenticated else "anonimo"
    rol = getattr(user, "rol_codigo", "") if user.is_authenticated else ""
    registrar_bloqueo_403(
        usuario=username,
        rol=rol,
        ip=obtener_ip_cliente(request),
        entidad=entidad,
        pk_entidad=pk_entidad,
        operacion=operacion,
        motivo=motivo,
        detalle=detalle,
    )
    return render(
        request,
        "403.html",
        {"motivo": motivo, "entidad": entidad, "operacion": operacion},
        status=403,
    )


def requerir_roles(*roles_permitidos: str, entidad: str = "Vista", operacion: str = "ACCESO"):
    """
    Decorador RBAC estricto en servidor.
    Si el usuario autenticado no tiene uno de los roles permitidos, registra
    BLOQUEADO_HTTP_403 en BitacoraOperacion y retorna HTTP 403.
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request: HttpRequest, *args, **kwargs):
            rol_usuario = getattr(request.user, "rol_codigo", "")
            if rol_usuario not in roles_permitidos:
                motivo = (
                    f"Acceso denegado por RBAC: el rol '{rol_usuario or 'SIN_ROL'}' "
                    f"no tiene permiso para {operacion} en {entidad}."
                )
                return respuesta_403_con_bitacora(
                    request,
                    entidad=entidad,
                    operacion=operacion,
                    motivo=motivo,
                    pk_entidad=str(kwargs.get("pk", "")),
                    detalle={"roles_permitidos": list(roles_permitidos)},
                )
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


class ViolacionSoDError(PermissionDenied):
    """Excepción específica para violaciones de Segregación de Funciones (RN07-RN09)."""
