"""
Service Layer de Gestión de Riesgos, Evaluaciones, Controles Anexo A y Tratamientos (RN03-RN07, RN12).
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.bitacora.services import registrar_bitacora, registrar_bloqueo_403
from apps.cuentas.decorators import ViolacionSoDError
from apps.cuentas.models import Rol
from apps.riesgos.models import (
    Control,
    EscenarioControl,
    EscenarioRiesgo,
    EvaluacionRiesgo,
    TratamientoRiesgo,
    validar_codigo_anexo_a_oficial,
)


def obtener_riesgo_vigente(escenario: EscenarioRiesgo) -> int | None:
    """RN06: R_vig = R_res vigente si existe; de lo contrario R_inh vigente."""
    res = escenario.evaluaciones.filter(
        tipo_evaluacion=EvaluacionRiesgo.TIPO_RESIDUAL, vigente=True
    ).first()
    if res:
        return res.puntaje
    inh = escenario.evaluaciones.filter(
        tipo_evaluacion=EvaluacionRiesgo.TIPO_INHERENTE, vigente=True
    ).first()
    return inh.puntaje if inh else None


def crear_escenario(*, datos: dict, controles=None, actor, ip: str = "127.0.0.1") -> EscenarioRiesgo:
    codigo_sim = datos["codigo_sim"].strip().upper()
    if not codigo_sim.startswith("SIM-"):
        raise ValidationError("Restricción Ley N.º 29733: el código debe iniciar con 'SIM-'.")

    with transaction.atomic():
        escenario = EscenarioRiesgo.objects.create(
            codigo_sim=codigo_sim,
            nombre=datos["nombre"],
            descripcion=datos.get("descripcion", ""),
            activo=datos["activo"],
            amenaza=datos["amenaza"],
            vulnerabilidad=datos["vulnerabilidad"],
            estado=datos.get("estado", EscenarioRiesgo.ESTADO_EN_ELABORACION),
            trimestre=datos.get("trimestre", "2026-Q1"),
            creado_por=actor,
        )
        if controles:
            for ctl in controles:
                EscenarioControl.objects.get_or_create(escenario=escenario, control=ctl)
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="EscenarioRiesgo",
            pk_entidad=escenario.pk,
            operacion="CREAR_ESCENARIO",
            resultado="EXITO",
            payload_nuevo={"codigo_sim": escenario.codigo_sim, "estado": escenario.estado},
        )
    return escenario


def actualizar_escenario(
    *, escenario: EscenarioRiesgo, datos: dict, controles=None, actor, ip: str = "127.0.0.1"
) -> EscenarioRiesgo:
    previo = {"nombre": escenario.nombre, "estado": escenario.estado, "trimestre": escenario.trimestre}
    with transaction.atomic():
        for field in ("nombre", "descripcion", "activo", "amenaza", "vulnerabilidad", "estado", "trimestre"):
            if field in datos:
                setattr(escenario, field, datos[field])
        escenario.save()
        if controles is not None:
            EscenarioControl.objects.filter(escenario=escenario).delete()
            for ctl in controles:
                EscenarioControl.objects.create(escenario=escenario, control=ctl)
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="EscenarioRiesgo",
            pk_entidad=escenario.pk,
            operacion="EDITAR_ESCENARIO",
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={"nombre": escenario.nombre, "estado": escenario.estado, "trimestre": escenario.trimestre},
        )
    return escenario


def registrar_evaluacion(
    *,
    escenario: EscenarioRiesgo,
    tipo_evaluacion: str,
    probabilidad: int,
    impacto: int,
    justificacion: str,
    actor,
    ip: str = "127.0.0.1",
) -> EvaluacionRiesgo:
    """
    RN01, RN03-RN06:
    - P, I enteros 1..5.
    - Justificación textual obligatoria.
    - Si es RESIDUAL exige al menos un control vinculado y nunca sobrescribe la INHERENTE.
    - Marca la evaluación anterior del mismo tipo como vigente=False antes de insertar la nueva.
    """
    if probabilidad < 1 or probabilidad > 5 or impacto < 1 or impacto > 5:
        raise ValidationError("RN01: Probabilidad e Impacto deben ser enteros entre 1 y 5.")
    if not justificacion or not justificacion.strip():
        raise ValidationError("RN05: La justificación textual es obligatoria.")
    if tipo_evaluacion == EvaluacionRiesgo.TIPO_RESIDUAL:
        if not EscenarioControl.objects.filter(escenario=escenario).exists():
            raise ValidationError(
                "RN05: La evaluación residual exige al menos un control del Anexo A vinculado al escenario."
            )

    with transaction.atomic():
        EvaluacionRiesgo.objects.filter(
            escenario=escenario,
            tipo_evaluacion=tipo_evaluacion,
            vigente=True,
        ).update(vigente=False)

        evaluacion = EvaluacionRiesgo.objects.create(
            escenario=escenario,
            tipo_evaluacion=tipo_evaluacion,
            probabilidad=probabilidad,
            impacto=impacto,
            justificacion=justificacion.strip(),
            vigente=True,
            fecha_evaluacion=timezone.localdate(),
            evaluador=actor,
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="EvaluacionRiesgo",
            pk_entidad=evaluacion.pk,
            operacion=f"REGISTRAR_EVALUACION_{tipo_evaluacion}",
            resultado="EXITO",
            payload_nuevo={
                "escenario": escenario.codigo_sim,
                "tipo": tipo_evaluacion,
                "P": probabilidad,
                "I": impacto,
                "R": evaluacion.puntaje,
                "zona": evaluacion.zona,
            },
        )
    return evaluacion


def crear_control(*, datos: dict, actor, ip: str = "127.0.0.1") -> Control:
    codigo_sim = datos["codigo_sim"].strip().upper()
    if not codigo_sim.startswith("SIM-"):
        raise ValidationError("Restricción Ley N.º 29733: el código del control debe iniciar con 'SIM-'.")
    validar_codigo_anexo_a_oficial(datos["codigo_anexo_a"], datos.get("dominio"))

    with transaction.atomic():
        control = Control.objects.create(
            codigo_sim=codigo_sim,
            codigo_anexo_a=datos["codigo_anexo_a"].strip(),
            nombre=datos["nombre"],
            dominio=datos["dominio"],
            descripcion=datos.get("descripcion", ""),
            estado=datos.get("estado", Control.ESTADO_PROPUESTO),
            responsable=datos.get("responsable"),
            fecha_ultima_revision=datos.get("fecha_ultima_revision"),
            periodicidad_dias=datos.get("periodicidad_dias", 90),
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="Control",
            pk_entidad=control.pk,
            operacion="CREAR_CONTROL",
            resultado="EXITO",
            payload_nuevo={
                "codigo_sim": control.codigo_sim,
                "codigo_anexo_a": control.codigo_anexo_a,
                "estado": control.estado,
            },
        )
    return control


def actualizar_control(*, control: Control, datos: dict, actor, ip: str = "127.0.0.1") -> Control:
    validar_codigo_anexo_a_oficial(
        datos.get("codigo_anexo_a", control.codigo_anexo_a),
        datos.get("dominio", control.dominio),
    )
    previo = {"estado": control.estado, "fecha_ultima_revision": str(control.fecha_ultima_revision)}
    with transaction.atomic():
        for field in (
            "codigo_anexo_a",
            "nombre",
            "dominio",
            "descripcion",
            "estado",
            "responsable",
            "fecha_ultima_revision",
            "periodicidad_dias",
        ):
            if field in datos:
                setattr(control, field, datos[field])
        control.save()
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="Control",
            pk_entidad=control.pk,
            operacion="EDITAR_CONTROL",
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={"estado": control.estado, "fecha_ultima_revision": str(control.fecha_ultima_revision)},
        )
    return control


def crear_tratamiento(*, datos: dict, actor, ip: str = "127.0.0.1") -> TratamientoRiesgo:
    """
    RN07: Si tipo_tratamiento == 'ACEPTAR' y R_vig >= 10, queda PENDIENTE_APROBACION
    hasta aprobación explícita de Gerencia General.
    """
    escenario = datos["escenario"]
    tipo = datos["tipo_tratamiento"]
    r_vig = obtener_riesgo_vigente(escenario)

    if tipo == TratamientoRiesgo.TIPO_ACEPTAR and r_vig is not None and r_vig >= 10:
        estado = TratamientoRiesgo.ESTADO_PENDIENTE
        aprobado_gerencia = False
    else:
        estado = TratamientoRiesgo.ESTADO_EN_EJECUCION
        aprobado_gerencia = False

    with transaction.atomic():
        tratamiento = TratamientoRiesgo.objects.create(
            escenario=escenario,
            tipo_tratamiento=tipo,
            descripcion=datos.get("descripcion", ""),
            responsable=datos.get("responsable"),
            fecha_objetivo=datos.get("fecha_objetivo"),
            aprobado_gerencia=aprobado_gerencia,
            estado=estado,
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="TratamientoRiesgo",
            pk_entidad=tratamiento.pk,
            operacion="CREAR_TRATAMIENTO",
            resultado="EXITO",
            payload_nuevo={
                "escenario": escenario.codigo_sim,
                "tipo": tipo,
                "r_vig": r_vig,
                "estado": estado,
            },
        )
    return tratamiento


def decidir_tratamiento_gerencia(
    *,
    tratamiento: TratamientoRiesgo,
    aprobar: bool,
    actor,
    ip: str = "127.0.0.1",
) -> TratamientoRiesgo:
    """
    RN07 + RN12:
    Validación de rol Gerencia General ANTES de abrir transaction.atomic() para que el evento
    BLOQUEADO_HTTP_403 nunca se pierda por rollback.
    """
    operacion = "APROBAR_TRATAMIENTO" if aprobar else "RECHAZAR_TRATAMIENTO"
    if getattr(actor, "rol_codigo", "") != Rol.GERENCIA_GENERAL:
        motivo = "Violación RN07: solo Gerencia General puede aprobar o rechazar aceptación de riesgos."
        registrar_bloqueo_403(
            usuario=actor.username,
            rol=getattr(actor, "rol_codigo", ""),
            ip=ip,
            entidad="TratamientoRiesgo",
            pk_entidad=tratamiento.pk,
            operacion=operacion,
            motivo=motivo,
            detalle={"escenario": tratamiento.escenario.codigo_sim},
        )
        raise ViolacionSoDError(motivo)

    previo = {"estado": tratamiento.estado, "aprobado_gerencia": tratamiento.aprobado_gerencia}
    with transaction.atomic():
        tratamiento.aprobado_gerencia = bool(aprobar)
        tratamiento.aprobado_por = actor
        tratamiento.fecha_aprobacion = timezone.now()
        tratamiento.estado = (
            TratamientoRiesgo.ESTADO_APROBADO if aprobar else TratamientoRiesgo.ESTADO_RECHAZADO
        )
        tratamiento.save()
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="TratamientoRiesgo",
            pk_entidad=tratamiento.pk,
            operacion=operacion,
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={
                "escenario": tratamiento.escenario.codigo_sim,
                "estado": tratamiento.estado,
                "aprobado_gerencia": tratamiento.aprobado_gerencia,
            },
        )
    return tratamiento
