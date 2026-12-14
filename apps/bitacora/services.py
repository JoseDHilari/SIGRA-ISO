"""
Servicios de trazabilidad forense inmutable (RN12).
"""
from typing import Any, Optional
from django.utils import timezone

from apps.bitacora.models import BitacoraOperacion


def registrar_bitacora(
    *,
    usuario: str,
    rol: str = "",
    ip: Optional[str] = None,
    entidad: str,
    pk_entidad: Any = "",
    operacion: str,
    resultado: str = "EXITO",
    payload_previo: Optional[dict] = None,
    payload_nuevo: Optional[dict] = None,
) -> BitacoraOperacion:
    """
    Inserta un registro inmutable (append-only) en BitacoraOperacion.
    Nota RN12: Cuando se registre un intento denegado (BLOQUEADO_HTTP_403),
    invocar esta función ANTES de abrir transaction.atomic() o fuera de la
    transacción revertida para garantizar persistencia ante rollbacks.
    """
    return BitacoraOperacion.objects.create(
        fecha_hora=timezone.now(),
        usuario=usuario or "anonimo",
        rol=rol or "",
        ip=ip,
        entidad=entidad,
        pk_entidad=str(pk_entidad) if pk_entidad is not None else "",
        operacion=operacion,
        resultado=resultado,
        payload_previo=payload_previo,
        payload_nuevo=payload_nuevo,
    )


def registrar_bloqueo_403(
    *,
    usuario: str,
    rol: str = "",
    ip: Optional[str] = None,
    entidad: str,
    pk_entidad: Any = "",
    operacion: str,
    motivo: str,
    detalle: Optional[dict] = None,
) -> BitacoraOperacion:
    payload = {"motivo": motivo}
    if detalle:
        payload.update(detalle)
    return registrar_bitacora(
        usuario=usuario,
        rol=rol,
        ip=ip,
        entidad=entidad,
        pk_entidad=pk_entidad,
        operacion=operacion,
        resultado="BLOQUEADO_HTTP_403",
        payload_previo=None,
        payload_nuevo=payload,
    )
