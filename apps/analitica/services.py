"""
Motor Avanzado DSS (Reducción Relativa + Algoritmo Lexicográfico ROA) y
Consolidación Gerencial MIS (Indicadores IND01-IND11 + Alertas deterministas).
"""
from decimal import Decimal
from django.db.models import Avg, Count, F, Q
from django.utils import timezone

from apps.activos.models import Activo, CategoriaActivo
from apps.analitica.models import (
    VistaActividadCriticaBitacora,
    VistaEfectividadControl,
    VistaEscenarioRiesgoVig,
    VistaHallazgoAccion,
)
from apps.auditoria.models import Hallazgo
from apps.riesgos.models import (
    Control,
    EscenarioControl,
    EscenarioRiesgo,
    TratamientoRiesgo,
    clasificar_zona_riesgo,
)

MSG_NO_APLICABLE = "No aplicable (sin casos en el periodo)"
DIAS_EXPIRACION_EVALUACION = 180


def _filtrar_escenarios_vista(filtros: dict):
    qs = VistaEscenarioRiesgoVig.objects.all()
    area = (filtros.get("area") or "").strip()
    categoria = (filtros.get("categoria") or "").strip()
    dominio = (filtros.get("dominio") or "").strip()
    trimestre = (filtros.get("trimestre") or "").strip()

    if area:
        qs = qs.filter(area=area)
    if categoria:
        qs = qs.filter(categoria_id=categoria)
    if trimestre:
        qs = qs.filter(trimestre=trimestre)
    if dominio:
        esc_ids = EscenarioControl.objects.filter(
            control__dominio=dominio
        ).values_list("escenario_id", flat=True).distinct()
        qs = qs.filter(escenario_id__in=esc_ids)
    return qs


def obtener_opciones_filtros() -> dict:
    return {
        "areas": list(
            Activo.objects.values_list("area", flat=True).distinct().order_by("area")
        ),
        "categorias": list(CategoriaActivo.objects.all().order_by("nombre")),
        "dominios": Control.DOMINIOS_CHOICES,
        "trimestres": list(
            EscenarioRiesgo.objects.filter(estado=EscenarioRiesgo.ESTADO_ACTIVO)
            .values_list("trimestre", flat=True)
            .distinct()
            .order_by("trimestre")
        ),
    }


def obtener_ranking_roa(filtros: dict | None = None) -> list[dict]:
    """
    Algoritmo ROA lexicográfico descendente sin pesos subjetivos:
    v(e) = (C1: R_vig, C2: V(a), C3: S_hall, C4: N_venc, C5: D_antig)
    """
    filtros = filtros or {}
    qs = _filtrar_escenarios_vista(filtros).order_by(
        F("c1_r_vig").desc(nulls_last=True),
        "-c2_v_activo",
        "-c3_s_hall",
        "-c4_n_venc",
        "-c5_d_antig",
        "codigo_sim",
    )

    ranking = []
    for pos, row in enumerate(qs, start=1):
        zona = clasificar_zona_riesgo(row.r_vig) if row.r_vig is not None else "Sin evaluar"
        ranking.append(
            {
                "posicion": pos,
                "escenario_id": row.escenario_id,
                "codigo_sim": row.codigo_sim,
                "nombre_escenario": row.nombre_escenario,
                "activo_codigo_sim": row.activo_codigo_sim,
                "activo_nombre": row.activo_nombre,
                "area": row.area,
                "categoria_nombre": row.categoria_nombre,
                "trimestre": row.trimestre,
                "r_inh": row.r_inh,
                "r_res": row.r_res,
                "r_vig": row.r_vig,
                "zona": zona,
                "rr_pct": float(row.rr_pct) if row.rr_pct is not None else None,
                "estado_reevaluacion": row.estado_reevaluacion,
                "c1_r_vig": row.c1_r_vig,
                "c2_v_activo": row.c2_v_activo,
                "c3_s_hall": row.c3_s_hall,
                "c4_n_venc": row.c4_n_venc,
                "c5_d_antig": row.c5_d_antig,
                "controles_vinculados": row.controles_vinculados,
                "tiene_tratamiento_aprobado": row.tiene_tratamiento_aprobado,
                "vector_roa": f"({row.c1_r_vig or 0}, {row.c2_v_activo}, {row.c3_s_hall}, {row.c4_n_venc}, {row.c5_d_antig})",
            }
        )
    return ranking


def obtener_matriz_5x5(filtros: dict | None = None) -> dict:
    """
    Construye matriz de calor 5x5 (Probabilidad 1..5 x Impacto 1..5) usando evaluación vigente
    (residual si existe; de lo contrario inherente).
    """
    filtros = filtros or {}
    qs = _filtrar_escenarios_vista(filtros)

    celdas = {}
    for p in range(1, 6):
        for i in range(1, 6):
            celdas[(p, i)] = {
                "probabilidad": p,
                "impacto": i,
                "puntaje": p * i,
                "zona": clasificar_zona_riesgo(p * i),
                "conteo": 0,
                "escenarios": [],
            }

    for row in qs:
        p = row.prob_res if row.r_res is not None else row.prob_inh
        i = row.imp_res if row.r_res is not None else row.imp_inh
        if p and i and (p, i) in celdas:
            celdas[(p, i)]["conteo"] += 1
            celdas[(p, i)]["escenarios"].append(row.codigo_sim)

    puntos_chart = []
    for (p, i), data in celdas.items():
        if data["conteo"] > 0:
            puntos_chart.append(
                {
                    "x": i,  # Impacto en eje X
                    "y": p,  # Probabilidad en eje Y
                    "r": min(8 + data["conteo"] * 4, 28),
                    "conteo": data["conteo"],
                    "puntaje": data["puntaje"],
                    "zona": data["zona"],
                    "escenarios": data["escenarios"],
                }
            )

    return {
        "celdas": list(celdas.values()),
        "puntos_chart": puntos_chart,
    }


def consolidar_indicadores_mis(filtros: dict | None = None) -> dict:
    """
    Calcula los 11 indicadores MIS (IND01-IND11) con filtros compartidos,
    excluyendo borradores EN_ELABORACION y mostrando 'No aplicable (sin casos en el periodo)'
    ante denominadores cero.
    """
    filtros = filtros or {}
    esc_qs = _filtrar_escenarios_vista(filtros)
    esc_ids = list(esc_qs.values_list("escenario_id", flat=True))
    total_esc = len(esc_ids)

    dominio = (filtros.get("dominio") or "").strip()
    trimestre = (filtros.get("trimestre") or "").strip()

    # IND01: Distribución de riesgos por zona (conteo y porcentaje)
    ind01 = {"Critico": 0, "Alto": 0, "Medio": 0, "Bajo": 0, "Sin_evaluar": 0}
    for row in esc_qs:
        if row.r_vig is None:
            ind01["Sin_evaluar"] += 1
        elif row.r_vig >= 17:
            ind01["Critico"] += 1
        elif row.r_vig >= 10:
            ind01["Alto"] += 1
        elif row.r_vig >= 5:
            ind01["Medio"] += 1
        else:
            ind01["Bajo"] += 1
    ind01_pct = {
        k: round((v / total_esc) * 100.0, 2) if total_esc > 0 else 0.0
        for k, v in ind01.items()
    }

    # IND02: Riesgos críticos/altos (R_vig >= 10) sin plan de tratamiento aprobado
    ind02 = esc_qs.filter(r_vig__gte=10, tiene_tratamiento_aprobado=False).count()

    # IND03: Escenarios sin evaluación vigente o expirada (> 180 días)
    ind03 = esc_qs.filter(
        Q(r_vig__isnull=True) | Q(c5_d_antig__gt=DIAS_EXPIRACION_EVALUACION)
    ).count()

    # IND04 y IND05: Controles del Anexo A (VistaEfectividadControl)
    ctl_qs = VistaEfectividadControl.objects.all()
    if dominio:
        ctl_qs = ctl_qs.filter(dominio=dominio)
    if filtros.get("area") or filtros.get("categoria") or trimestre:
        ctl_ids = EscenarioControl.objects.filter(
            escenario_id__in=esc_ids
        ).values_list("control_id", flat=True).distinct()
        ctl_qs = ctl_qs.filter(control_id__in=ctl_ids)

    estados_ctl = {
        Control.ESTADO_PROPUESTO: 0,
        Control.ESTADO_EN_IMPLEMENTACION: 0,
        Control.ESTADO_IMPLEMENTADO: 0,
        Control.ESTADO_VERIFICADO: 0,
    }
    for item in ctl_qs.values("estado").annotate(total=Count("control_id")):
        estados_ctl[item["estado"]] = item["total"]
    ind04 = estados_ctl
    ind05 = ctl_qs.filter(revision_vencida=True).count()

    # IND06: Hallazgos abiertos por severidad
    hal_qs = Hallazgo.objects.all()
    if trimestre:
        hal_qs = hal_qs.filter(auditoria__periodo=trimestre)
    if dominio:
        hal_qs = hal_qs.filter(control__dominio=dominio)
    if filtros.get("area") or filtros.get("categoria"):
        hal_qs = hal_qs.filter(escenario_id__in=esc_ids)

    hal_abiertos = hal_qs.exclude(estado_hal=Hallazgo.ESTADO_CERRADO)
    ind06 = {
        "MAYOR": hal_abiertos.filter(severidad=Hallazgo.SEV_MAYOR).count(),
        "MENOR": hal_abiertos.filter(severidad=Hallazgo.SEV_MENOR).count(),
        "OBSERVACION": hal_abiertos.filter(severidad=Hallazgo.SEV_OBSERVACION).count(),
    }

    # IND07: Acciones correctivas pendientes y vencidas (VistaHallazgoAccion)
    acc_qs = VistaHallazgoAccion.objects.all()
    if trimestre:
        acc_qs = acc_qs.filter(periodo=trimestre)
    if filtros.get("area") or filtros.get("categoria") or dominio:
        acc_qs = acc_qs.filter(escenario_id__in=esc_ids)

    acc_pendientes = acc_qs.exclude(estado_acc="CERRADA_VERIFICADA")
    pend_count = acc_pendientes.count()
    venc_count = acc_pendientes.filter(vencida=True).count()
    pct_venc = round((venc_count / pend_count) * 100.0, 2) if pend_count > 0 else None
    ind07 = {
        "pendientes": pend_count,
        "vencidas": venc_count,
        "pct_vencidas": pct_venc,
        "pct_vencidas_texto": f"{pct_venc}%" if pct_venc is not None else MSG_NO_APLICABLE,
        "cerradas_verificadas": acc_qs.filter(estado_acc="CERRADA_VERIFICADA").count(),
    }

    # IND08: Tiempo medio de cierre de hallazgos (días)
    hal_cerrados = hal_qs.filter(
        estado_hal=Hallazgo.ESTADO_CERRADO, fecha_cierre__isnull=False
    )
    dias_cierre = [
        max((h.fecha_cierre - h.fecha_deteccion).days, 0) for h in hal_cerrados
    ]
    if dias_cierre:
        ind08 = round(sum(dias_cierre) / len(dias_cierre), 2)
        ind08_texto = f"{ind08} días"
    else:
        ind08 = None
        ind08_texto = MSG_NO_APLICABLE

    # IND09: Completitud de gestión de riesgos (%)
    # Fórmula Plan Sec. 11.1: 100 × (escenarios con custodio, evaluación vigente y tratamiento documentado) / total
    if total_esc > 0:
        esc_con_trat = set(
            TratamientoRiesgo.objects.filter(escenario_id__in=esc_ids)
            .values_list("escenario_id", flat=True)
            .distinct()
        )
        completos = esc_qs.filter(
            r_vig__isnull=False, escenario_id__in=esc_con_trat
        ).count()
        ind09 = round((completos / total_esc) * 100.0, 2)
        ind09_texto = f"{ind09}%"
    else:
        ind09 = None
        ind09_texto = MSG_NO_APLICABLE

    # IND10: Reducción relativa promedio de riesgo (%)
    rr_agg = esc_qs.filter(rr_pct__isnull=False).aggregate(prom=Avg("rr_pct"))["prom"]
    if rr_agg is not None:
        ind10 = round(float(rr_agg), 2)
        ind10_texto = f"{ind10}%"
    else:
        ind10 = None
        ind10_texto = MSG_NO_APLICABLE

    # IND11: Actividad crítica en bitácora (VistaActividadCriticaBitacora)
    bit_qs = VistaActividadCriticaBitacora.objects.all()
    ind11 = {
        "total": bit_qs.count(),
        "bloqueados_403": bit_qs.filter(resultado="BLOQUEADO_HTTP_403").count(),
        "aprobaciones": bit_qs.filter(operacion__in=["APROBACION", "APROBAR_TRATAMIENTO"]).count(),
        "cierres_verificados": bit_qs.filter(operacion="CIERRE_VERIFICADO").count(),
        "rechazos": bit_qs.filter(operacion__in=["RECHAZAR_TRATAMIENTO", "RECHAZAR_CIERRE"]).count(),
    }

    return {
        "total_escenarios_activos": total_esc,
        "IND01": ind01,
        "IND01_pct": ind01_pct,
        "IND02": ind02,
        "IND03": ind03,
        "IND04": ind04,
        "IND05": ind05,
        "IND06": ind06,
        "IND07": ind07,
        "IND08": ind08,
        "IND08_texto": ind08_texto,
        "IND09": ind09,
        "IND09_texto": ind09_texto,
        "IND10": ind10,
        "IND10_texto": ind10_texto,
        "IND11": ind11,
    }


def generar_alertas_deterministas(indicadores: dict) -> list[dict]:
    alertas = []
    if indicadores["IND02"] > 0:
        alertas.append(
            {
                "nivel": "danger",
                "codigo": "ALT-IND02",
                "mensaje": f"{indicadores['IND02']} escenario(s) con riesgo Alto/Crítico (R_vig >= 10) sin plan de tratamiento aprobado.",
            }
        )
    if indicadores["IND07"]["vencidas"] > 0:
        alertas.append(
            {
                "nivel": "danger",
                "codigo": "ALT-IND07",
                "mensaje": f"{indicadores['IND07']['vencidas']} acción(es) correctiva(s) vencida(s) sin cierre verificado (RN11).",
            }
        )
    if indicadores["IND05"] > 0:
        alertas.append(
            {
                "nivel": "warning",
                "codigo": "ALT-IND05",
                "mensaje": f"{indicadores['IND05']} control(es) del Anexo A con revisión periódica vencida (RN10).",
            }
        )
    if indicadores["IND03"] > 0:
        alertas.append(
            {
                "nivel": "warning",
                "codigo": "ALT-IND03",
                "mensaje": f"{indicadores['IND03']} escenario(s) sin evaluación vigente o con evaluación expirada (> {DIAS_EXPIRACION_EVALUACION} días).",
            }
        )
    if indicadores["IND11"]["bloqueados_403"] > 0:
        alertas.append(
            {
                "nivel": "info",
                "codigo": "ALT-IND11",
                "mensaje": f"{indicadores['IND11']['bloqueados_403']} intento(s) denegado(s) BLOQUEADO_HTTP_403 registrado(s) en bitácora forense.",
            }
        )
    return alertas


def construir_payload_analitica(filtros: dict | None = None) -> dict:
    filtros = filtros or {}
    indicadores = consolidar_indicadores_mis(filtros)
    ranking_roa = obtener_ranking_roa(filtros)
    matriz_5x5 = obtener_matriz_5x5(filtros)
    alertas = generar_alertas_deterministas(indicadores)
    return {
        "timestamp_corte": timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M:%S %Z"),
        "filtros": {
            "area": filtros.get("area") or "",
            "categoria": filtros.get("categoria") or "",
            "dominio": filtros.get("dominio") or "",
            "trimestre": filtros.get("trimestre") or "",
        },
        "indicadores": indicadores,
        "ranking_roa": ranking_roa,
        "matriz_5x5": matriz_5x5,
        "alertas": alertas,
    }
