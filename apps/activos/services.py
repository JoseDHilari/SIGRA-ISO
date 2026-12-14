"""
Service Layer para Activos C-I-A (RN01-RN02 + trazabilidad bitácora).
"""
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.activos.models import Activo
from apps.bitacora.services import registrar_bitacora


def _validar_escala_cia(val_c: int, val_i: int, val_a: int):
    for nombre, valor in (("Confidencialidad (C)", val_c), ("Integridad (I)", val_i), ("Disponibilidad (A)", val_a)):
        if not isinstance(valor, int) or valor < 1 or valor > 5:
            raise ValidationError(f"RN01: {nombre} debe ser un entero entre 1 y 5.")


def crear_activo(*, datos: dict, actor, ip: str = "127.0.0.1") -> Activo:
    _validar_escala_cia(datos["val_c"], datos["val_i"], datos["val_a"])
    codigo_sim = datos["codigo_sim"].strip().upper()
    if not codigo_sim.startswith("SIM-"):
        raise ValidationError("Restricción Ley N.º 29733: el código del activo debe iniciar con 'SIM-'.")

    with transaction.atomic():
        activo = Activo.objects.create(
            codigo_sim=codigo_sim,
            nombre=datos["nombre"],
            descripcion=datos.get("descripcion", ""),
            categoria=datos["categoria"],
            area=datos["area"],
            custodio=datos["custodio"],
            val_c=datos["val_c"],
            val_i=datos["val_i"],
            val_a=datos["val_a"],
        )
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="Activo",
            pk_entidad=activo.pk,
            operacion="CREAR_ACTIVO",
            resultado="EXITO",
            payload_nuevo={
                "codigo_sim": activo.codigo_sim,
                "C": activo.val_c,
                "I": activo.val_i,
                "A": activo.val_a,
                "V": activo.valor_intrinseco,
            },
        )
    return activo


def actualizar_activo(*, activo: Activo, datos: dict, actor, ip: str = "127.0.0.1") -> Activo:
    _validar_escala_cia(datos["val_c"], datos["val_i"], datos["val_a"])
    previo = {
        "nombre": activo.nombre,
        "area": activo.area,
        "C": activo.val_c,
        "I": activo.val_i,
        "A": activo.val_a,
        "V": activo.valor_intrinseco,
    }
    with transaction.atomic():
        for field in ("nombre", "descripcion", "categoria", "area", "custodio", "val_c", "val_i", "val_a"):
            if field in datos:
                setattr(activo, field, datos[field])
        activo.save()
        registrar_bitacora(
            usuario=actor.username,
            rol=actor.rol_codigo,
            ip=ip,
            entidad="Activo",
            pk_entidad=activo.pk,
            operacion="EDITAR_ACTIVO",
            resultado="EXITO",
            payload_previo=previo,
            payload_nuevo={
                "nombre": activo.nombre,
                "area": activo.area,
                "C": activo.val_c,
                "I": activo.val_i,
                "A": activo.val_a,
                "V": activo.valor_intrinseco,
            },
        )
    return activo
