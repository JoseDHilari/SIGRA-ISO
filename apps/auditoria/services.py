"""
Service Layer de Auditorías, Hallazgos y Acciones Correctivas con SoD (RN08, RN09, RN12).
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo
from apps.bitacora.services import registrar_bitacora, registrar_bloqueo_403
from apps.cuentas.decorators import ViolacionSoDError
from apps.cuentas.models import Rol


def crear_auditoria(*, datos: dict, actor, ip: str = "127.0.0.1") -> Auditoria:
    codigo_sim = datos["codigo_sim"].strip().upper()
    if not codigo_sim.startswith("SIM-"):
        raise ValidationError("Restricción Ley N.º 29733: el código debe iniciar con 'SIM-'.")

    with transaction.atomic():
        aud = Auditoria.objects.create(
            codigo_sim=codigo_sim,
            titulo=datos["titulo"],
            alcance=datos["alcance"],
            periodo=datos["periodo"],
            criterios=datos.get("criterios", "ISO/IEC 27001:2022"),
            estado=datos.get("estado", Auditoria.ESTADO_PLANIFICADA),
            fecha_inicio=datos.get("fecha_inicio") or timezone.localdate(),
            fecha_fin=datos.get("fecha_fin"),
            id_auditor=actor,
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="Auditoria",
            pk_entidad=aud.pk,
            operacion="CREAR_AUDITORIA",
            resultado="EXITO",
            payload_nuevo={"codigo_sim": aud.codigo_sim, "periodo": aud.periodo},
        )
    return aud


def crear_hallazgo(*, datos: dict, actor, ip: str = "127.0.0.1") -> Hallazgo:
    codigo_sim = datos["codigo_sim"].strip().upper()
    if not codigo_sim.startswith("SIM-"):
        raise ValidationError("Restricción Ley N.º 29733: el código debe iniciar con 'SIM-'.")

    with transaction.atomic():
        hal = Hallazgo.objects.create(
            codigo_sim=codigo_sim,
            titulo=datos["titulo"],
            descripcion=datos["descripcion"],
            severidad=datos["severidad"],
            estado_hal=Hallazgo.ESTADO_ABIERTO,
            auditoria=datos["auditoria"],
            control=datos.get("control"),
            escenario=datos.get("escenario"),
            id_auditor=actor,
            fecha_deteccion=datos.get("fecha_deteccion") or timezone.localdate(),
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="Hallazgo",
            pk_entidad=hal.pk,
            operacion="CREAR_HALLAZGO",
            resultado="EXITO",
            payload_nuevo={"codigo_sim": hal.codigo_sim, "severidad": hal.severidad},
        )
    return hal


def crear_accion_correctiva(*, datos: dict, actor, ip: str = "127.0.0.1") -> AccionCorrectiva:
    """
    RN08 (SoD 1) + RN12:
    Validación de SoD ANTES de abrir transaction.atomic() para preservar el evento
    BLOQUEADO_HTTP_403 fuera de cualquier rollback.
    """
    hallazgo: Hallazgo = datos["id_hallazgo"]
    responsable = datos["id_responsable"]

    if responsable.id == hallazgo.id_auditor_id or getattr(responsable, "rol_codigo", "") == Rol.AUDITOR_INTERNO:
        motivo = (
            "Violación SoD (RN08): el responsable de la acción correctiva no puede ser "
            "el auditor del hallazgo ni tener el rol Auditor Interno."
        )
        registrar_bloqueo_403(
            usuario=actor.username,
            rol=getattr(actor, "rol_codigo", ""),
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=datos.get("codigo_sim", ""),
            operacion="CREAR_ACCION_CORRECTIVA",
            motivo=motivo,
            detalle={
                "hallazgo": hallazgo.codigo_sim,
                "responsable_intentado": responsable.username,
            },
        )
        raise ViolacionSoDError(motivo)

    codigo_sim = datos["codigo_sim"].strip().upper()
    if not codigo_sim.startswith("SIM-"):
        raise ValidationError("Restricción Ley N.º 29733: el código debe iniciar con 'SIM-'.")

    with transaction.atomic():
        acc = AccionCorrectiva.objects.create(
            codigo_sim=codigo_sim,
            descripcion=datos["descripcion"],
            id_hallazgo=hallazgo,
            id_responsable=responsable,
            fecha_compromiso=datos["fecha_compromiso"],
            estado_acc=AccionCorrectiva.ESTADO_ABIERTA,
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=acc.pk,
            operacion="CREAR_ACCION_CORRECTIVA",
            resultado="EXITO",
            payload_nuevo={
                "codigo_sim": acc.codigo_sim,
                "hallazgo": hallazgo.codigo_sim,
                "responsable": responsable.username,
            },
        )
    return acc


def adjuntar_evidencia_accion(
    *,
    accion: AccionCorrectiva,
    archivo_evidencia,
    actor,
    ip: str = "127.0.0.1",
) -> AccionCorrectiva:
    """
    Solo el Custodio responsable asignado puede adjuntar evidencia de ejecución.
    """
    if getattr(actor, "rol_codigo", "") != Rol.JEFE_TI_CUSTODIO or actor.id != accion.id_responsable_id:
        motivo = "Solo el Jefe de TI / Custodio asignado como responsable puede adjuntar evidencia."
        registrar_bloqueo_403(
            usuario=actor.username,
            rol=getattr(actor, "rol_codigo", ""),
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=accion.pk,
            operacion="ADJUNTAR_EVIDENCIA",
            motivo=motivo,
        )
        raise ViolacionSoDError(motivo)

    if not archivo_evidencia:
        raise ValidationError("Debe adjuntar un archivo de evidencia válido.")

    previo = {"estado_acc": accion.estado_acc, "evidencia": str(accion.evidencia)}
    with transaction.atomic():
        accion.evidencia = archivo_evidencia
        accion.estado_acc = AccionCorrectiva.ESTADO_PENDIENTE_VERIFICACION
        accion.save()
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=accion.pk,
            operacion="ADJUNTAR_EVIDENCIA",
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={"estado_acc": accion.estado_acc, "evidencia": str(accion.evidencia)},
        )
    return accion


def verificar_cierre_accion(
    *,
    accion: AccionCorrectiva,
    aprobar: bool,
    comentario: str = "",
    actor,
    ip: str = "127.0.0.1",
) -> AccionCorrectiva:
    """
    RN09 (SoD 2) + RN12:
    Validaciones de rol Auditor Interno y id_verificador != id_responsable ANTES
    de transaction.atomic() para garantizar que BLOQUEADO_HTTP_403 nunca se pierda por rollback.
    """
    operacion = "CIERRE_VERIFICADO" if aprobar else "RECHAZAR_CIERRE"

    if getattr(actor, "rol_codigo", "") != Rol.AUDITOR_INTERNO:
        motivo = "Violación SoD (RN09): solo el rol Auditor Interno puede verificar o rechazar el cierre."
        registrar_bloqueo_403(
            usuario=actor.username,
            rol=getattr(actor, "rol_codigo", ""),
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=accion.pk,
            operacion=operacion,
            motivo=motivo,
        )
        raise ViolacionSoDError(motivo)

    if actor.id == accion.id_responsable_id:
        motivo = "Violación SoD (RN09): el verificador no puede aprobar/cerrar su propia acción correctiva."
        registrar_bloqueo_403(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=accion.pk,
            operacion=operacion,
            motivo=motivo,
        )
        raise ViolacionSoDError(motivo)

    if aprobar and (not accion.evidencia or not str(accion.evidencia).strip()):
        raise ValidationError("RN09: El cierre verificado exige evidencia adjunta no vacía.")

    previo = {"estado_acc": accion.estado_acc, "fecha_cierre": str(accion.fecha_cierre)}
    with transaction.atomic():
        accion.id_verificador = actor
        accion.comentario_verificacion = comentario.strip()
        if aprobar:
            accion.estado_acc = AccionCorrectiva.ESTADO_CERRADA_VERIFICADA
            accion.fecha_cierre = timezone.localdate()
        else:
            accion.estado_acc = AccionCorrectiva.ESTADO_RECHAZADA
            accion.fecha_cierre = None
        accion.save()

        # Si todas las acciones del hallazgo están cerradas verificadas, cerrar el hallazgo
        if aprobar:
            hallazgo = accion.id_hallazgo
            pendientes = hallazgo.acciones.exclude(
                estado_acc=AccionCorrectiva.ESTADO_CERRADA_VERIFICADA
            ).exists()
            if not pendientes and hallazgo.estado_hal != Hallazgo.ESTADO_CERRADO:
                hallazgo.estado_hal = Hallazgo.ESTADO_CERRADO
                hallazgo.fecha_cierre = timezone.localdate()
                hallazgo.save()

        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="AccionCorrectiva",
            pk_entidad=accion.pk,
            operacion=operacion,
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={
                "codigo_sim": accion.codigo_sim,
                "estado_acc": accion.estado_acc,
                "verificador": actor.username,
            },
        )
    return accion
