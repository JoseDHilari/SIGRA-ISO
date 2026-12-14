import csv
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render

from apps.analitica.services import (
    construir_payload_analitica,
    obtener_opciones_filtros,
)
from apps.bitacora.services import registrar_bitacora
from apps.cuentas.decorators import obtener_ip_cliente, requerir_roles
from apps.cuentas.models import Rol


ROLES_ANALITICA = (
    Rol.GERENCIA_GENERAL,
    Rol.OFICIAL_SEGURIDAD,
    Rol.AUDITOR_INTERNO,
    Rol.JEFE_TI_CUSTODIO,
)


def _extraer_filtros(request) -> dict:
    area = request.GET.get("area", "").strip()
    # Sec. 3.4: Jefe de TI / Custodio no ve áreas ajenas
    if getattr(request.user, "es_custodio", False):
        area = request.user.area
    return {
        "area": area,
        "categoria": request.GET.get("categoria", "").strip(),
        "dominio": request.GET.get("dominio", "").strip(),
        "trimestre": request.GET.get("trimestre", "").strip(),
    }


@requerir_roles(
    *ROLES_ANALITICA,
    entidad="DashboardMIS",
    operacion="CONSULTAR_DASHBOARD_MIS",
)
def dashboard_mis(request):
    filtros = _extraer_filtros(request)
    payload = construir_payload_analitica(filtros)
    opciones = obtener_opciones_filtros()
    return render(
        request,
        "analitica/dashboard_mis.html",
        {
            "payload": payload,
            "indicadores": payload["indicadores"],
            "ranking_roa": payload["ranking_roa"],
            "alertas": payload["alertas"],
            "filtros": filtros,
            "opciones": opciones,
        },
    )


@requerir_roles(
    *ROLES_ANALITICA,
    entidad="DashboardMIS",
    operacion="API_ROA_MATRIZ",
)
def api_roa_matriz(request):
    """
    Endpoint interno REST/JSON (/api/analitica/roa-matriz/) consumido por fetch()
    en Chart.js para refrescar asíncronamente la matriz 5x5, el ranking ROA y los
    indicadores IND01-IND11 sin recargar la página.
    """
    filtros = _extraer_filtros(request)
    payload = construir_payload_analitica(filtros)
    return JsonResponse(payload)


@requerir_roles(
    *ROLES_ANALITICA,
    entidad="DashboardMIS",
    operacion="EXPORTAR_CSV_MIS",
)
def exportar_csv_trazable(request):
    """
    Exportación nativa CSV trazable con fecha de corte, filtros activos, usuario emisor,
    resumen de IND01-IND11 y detalle completo del ranking ROA (C1..C5).
    """
    filtros = _extraer_filtros(request)
    payload = construir_payload_analitica(filtros)
    ind = payload["indicadores"]

    registrar_bitacora(
        usuario=request.user.username,
        rol=request.user.rol_codigo,
        ip=obtener_ip_cliente(request),
        entidad="DashboardMIS",
        pk_entidad="CSV_MIS_ROA",
        operacion="EXPORTAR_CSV_MIS",
        resultado="EXITO",
        payload_nuevo={
            "fecha_corte": payload["timestamp_corte"],
            "filtros": filtros,
            "escenarios_exportados": len(payload["ranking_roa"]),
        },
    )

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="sigra_iso_mis_roa.csv"'
    # BOM UTF-8 para abrir tildes correctamente en Excel
    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow(["REPORTE TRAZABLE SIGRA-ISO (MIS + RANKING ROA)"])
    writer.writerow(["Organización", "Cooperativa de Ahorro y Crédito Fortaleza (Datos 100% SIM-)"])
    writer.writerow(["Fecha de corte", payload["timestamp_corte"]])
    writer.writerow(["Usuario emisor", request.user.username])
    writer.writerow(["Rol emisor", request.user.rol_codigo])
    writer.writerow(
        [
            "Filtros activos",
            f"area={filtros['area'] or 'TODAS'} | categoria={filtros['categoria'] or 'TODAS'} | "
            f"dominio={filtros['dominio'] or 'TODOS'} | trimestre={filtros['trimestre'] or 'TODOS'}",
        ]
    )
    writer.writerow([])

    writer.writerow(["RESUMEN INDICADORES MIS (IND01-IND11)"])
    writer.writerow(["Indicador", "Descripción", "Valor"])
    writer.writerow(["IND01", "Distribución por zona (Crítico/Alto/Medio/Bajo/Sin evaluar)", str(ind["IND01"])])
    writer.writerow(["IND02", "Riesgos críticos/altos (R_vig >= 10) sin tratamiento aprobado", ind["IND02"]])
    writer.writerow(["IND03", "Escenarios sin evaluación vigente o expirada", ind["IND03"]])
    writer.writerow(["IND04", "Estado de implementación de controles Anexo A", str(ind["IND04"])])
    writer.writerow(["IND05", "Controles con revisión periódica vencida", ind["IND05"]])
    writer.writerow(["IND06", "Hallazgos abiertos por severidad", str(ind["IND06"])])
    writer.writerow(["IND07", "Acciones correctivas pendientes / vencidas / cerradas", str(ind["IND07"])])
    writer.writerow(["IND08", "Tiempo medio de cierre de hallazgos (días)", ind["IND08_texto"]])
    writer.writerow(["IND09", "Completitud de gestión de riesgos (%)", ind["IND09_texto"]])
    writer.writerow(["IND10", "Reducción relativa promedio de riesgo (%)", ind["IND10_texto"]])
    writer.writerow(["IND11", "Actividad crítica en bitácora", str(ind["IND11"])])
    writer.writerow([])

    writer.writerow(["RANKING LEXICOGRÁFICO ROA (C1..C5)"])
    writer.writerow(
        [
            "Posición",
            "Código Escenario",
            "Escenario",
            "Activo",
            "Área",
            "Trimestre",
            "R_inh",
            "R_res",
            "Estado Reevaluación",
            "RR (%)",
            "C1 (R_vig)",
            "C2 (V_activo)",
            "C3 (S_hall)",
            "C4 (N_venc)",
            "C5 (D_antig)",
            "Zona",
        ]
    )
    for r in payload["ranking_roa"]:
        writer.writerow(
            [
                r["posicion"],
                r["codigo_sim"],
                r["nombre_escenario"],
                f"{r['activo_codigo_sim']} - {r['activo_nombre']}",
                r["area"],
                r["trimestre"],
                r["r_inh"] if r["r_inh"] is not None else "",
                r["r_res"] if r["r_res"] is not None else "Sin reevaluación residual",
                r["estado_reevaluacion"],
                f"{r['rr_pct']:.2f}" if r["rr_pct"] is not None else "",
                r["c1_r_vig"] if r["c1_r_vig"] is not None else "",
                r["c2_v_activo"],
                r["c3_s_hall"],
                r["c4_n_venc"],
                r["c5_d_antig"],
                r["zona"],
            ]
        )

    return response
