from django.db import migrations


FORWARD_SQL = """
-- 1. Vista_EscenarioRiesgoVig (Grano: 1 fila por escenario ACTIVO)
CREATE OR REPLACE VIEW vista_escenarioriesgovig AS
WITH base AS (
    SELECT
        e.id AS escenario_id,
        e.codigo_sim,
        e.nombre AS nombre_escenario,
        e.trimestre,
        a.id AS activo_id,
        a.codigo_sim AS activo_codigo_sim,
        a.nombre AS activo_nombre,
        a.area,
        cat.id AS categoria_id,
        cat.nombre AS categoria_nombre,
        MAX(CASE WHEN ev.tipo_evaluacion = 'INHERENTE' AND ev.vigente THEN ev.probabilidad * ev.impacto END) AS r_inh,
        MAX(CASE WHEN ev.tipo_evaluacion = 'INHERENTE' AND ev.vigente THEN ev.probabilidad END) AS prob_inh,
        MAX(CASE WHEN ev.tipo_evaluacion = 'INHERENTE' AND ev.vigente THEN ev.impacto END) AS imp_inh,
        MAX(CASE WHEN ev.tipo_evaluacion = 'RESIDUAL' AND ev.vigente THEN ev.probabilidad * ev.impacto END) AS r_res,
        MAX(CASE WHEN ev.tipo_evaluacion = 'RESIDUAL' AND ev.vigente THEN ev.probabilidad END) AS prob_res,
        MAX(CASE WHEN ev.tipo_evaluacion = 'RESIDUAL' AND ev.vigente THEN ev.impacto END) AS imp_res,
        GREATEST(a.val_c, a.val_i, a.val_a) AS c2_v_activo,
        COALESCE(
            MAX(
                CASE
                    WHEN h.estado_hal <> 'CERRADO' THEN
                        CASE h.severidad
                            WHEN 'MAYOR' THEN 2
                            WHEN 'MENOR' THEN 1
                            ELSE 0
                        END
                    ELSE 0
                END
            ),
            0
        ) AS c3_s_hall,
        COUNT(
            DISTINCT CASE
                WHEN acc.estado_acc <> 'CERRADA_VERIFICADA'
                     AND acc.fecha_compromiso < (CURRENT_TIMESTAMP AT TIME ZONE 'America/Lima')::date
                THEN acc.id
            END
        )::integer AS c4_n_venc,
        COALESCE(
            MAX(CASE WHEN ev.tipo_evaluacion = 'RESIDUAL' AND ev.vigente THEN ev.fecha_evaluacion END),
            MAX(CASE WHEN ev.tipo_evaluacion = 'INHERENTE' AND ev.vigente THEN ev.fecha_evaluacion END)
        ) AS fecha_ultima_eval,
        COUNT(DISTINCT ec.control_id)::integer AS controles_vinculados,
        COALESCE(
            BOOL_OR(t.estado IN ('APROBADO', 'COMPLETADO') OR t.aprobado_gerencia = TRUE),
            FALSE
        ) AS tiene_tratamiento_aprobado
    FROM riesgos_escenarioriesgo e
    INNER JOIN activos_activo a ON a.id = e.activo_id
    INNER JOIN activos_categoriaactivo cat ON cat.id = a.categoria_id
    LEFT JOIN riesgos_evaluacionriesgo ev ON ev.escenario_id = e.id AND ev.vigente = TRUE
    LEFT JOIN riesgos_escenariocontrol ec ON ec.escenario_id = e.id
    LEFT JOIN riesgos_tratamientoriesgo t ON t.escenario_id = e.id
    LEFT JOIN auditoria_hallazgo h ON h.escenario_id = e.id
    LEFT JOIN auditoria_accioncorrectiva acc ON acc.id_hallazgo = h.id
    WHERE e.estado = 'ACTIVO'
    GROUP BY
        e.id, e.codigo_sim, e.nombre, e.trimestre,
        a.id, a.codigo_sim, a.nombre, a.area, a.val_c, a.val_i, a.val_a,
        cat.id, cat.nombre
)
SELECT
    escenario_id,
    codigo_sim,
    nombre_escenario,
    trimestre,
    activo_id,
    activo_codigo_sim,
    activo_nombre,
    area,
    categoria_id,
    categoria_nombre,
    r_inh,
    prob_inh,
    imp_inh,
    r_res,
    prob_res,
    imp_res,
    COALESCE(r_res, r_inh) AS r_vig,
    CASE
        WHEN r_inh IS NOT NULL AND r_inh > 0 AND r_res IS NOT NULL
        THEN ROUND(((1.0 - (r_res::numeric / r_inh::numeric)) * 100.0), 2)
        ELSE NULL
    END AS rr_pct,
    CASE
        WHEN r_res IS NULL THEN 'Sin reevaluación residual'
        ELSE 'Reevaluado'
    END AS estado_reevaluacion,
    COALESCE(r_res, r_inh) AS c1_r_vig,
    c2_v_activo,
    c3_s_hall,
    c4_n_venc,
    fecha_ultima_eval,
    COALESCE(((CURRENT_TIMESTAMP AT TIME ZONE 'America/Lima')::date - fecha_ultima_eval), 0)::integer AS c5_d_antig,
    controles_vinculados,
    tiene_tratamiento_aprobado
FROM base;

-- 2. Vista_EfectividadControl (Grano: 1 fila por control del Anexo A)
CREATE OR REPLACE VIEW vista_efectividadcontrol AS
SELECT
    c.id AS control_id,
    c.codigo_sim,
    c.codigo_anexo_a,
    c.nombre,
    c.dominio,
    c.estado,
    c.fecha_ultima_revision,
    c.periodicidad_dias,
    COUNT(DISTINCT ec.escenario_id)::integer AS escenarios_asociados,
    CASE
        WHEN c.fecha_ultima_revision IS NOT NULL
        THEN (c.fecha_ultima_revision + c.periodicidad_dias)
        ELSE NULL
    END AS fecha_proxima_revision,
    CASE
        WHEN c.fecha_ultima_revision IS NOT NULL
        THEN ((c.fecha_ultima_revision + c.periodicidad_dias) - (CURRENT_TIMESTAMP AT TIME ZONE 'America/Lima')::date)::integer
        ELSE NULL
    END AS dias_para_revision,
    CASE
        WHEN c.fecha_ultima_revision IS NOT NULL
             AND (CURRENT_TIMESTAMP AT TIME ZONE 'America/Lima')::date > (c.fecha_ultima_revision + c.periodicidad_dias)
        THEN TRUE
        ELSE FALSE
    END AS revision_vencida,
    COUNT(DISTINCT CASE WHEN h.estado_hal <> 'CERRADO' THEN h.id END)::integer AS hallazgos_abiertos
FROM riesgos_control c
LEFT JOIN riesgos_escenariocontrol ec ON ec.control_id = c.id
LEFT JOIN auditoria_hallazgo h ON h.control_id = c.id
GROUP BY
    c.id, c.codigo_sim, c.codigo_anexo_a, c.nombre, c.dominio,
    c.estado, c.fecha_ultima_revision, c.periodicidad_dias;

-- 3. Vista_HallazgoAccion (Grano: 1 fila por acción correctiva)
CREATE OR REPLACE VIEW vista_hallazgoaccion AS
SELECT
    acc.id AS accion_id,
    acc.codigo_sim AS accion_codigo_sim,
    acc.estado_acc,
    acc.fecha_compromiso,
    acc.fecha_cierre,
    acc.evidencia,
    acc.id_responsable,
    acc.id_verificador,
    h.id AS hallazgo_id,
    h.codigo_sim AS hallazgo_codigo_sim,
    h.severidad,
    h.estado_hal,
    aud.id AS auditoria_id,
    aud.periodo,
    h.control_id,
    h.escenario_id,
    h.id_auditor,
    CASE
        WHEN acc.estado_acc <> 'CERRADA_VERIFICADA'
        THEN ((CURRENT_TIMESTAMP AT TIME ZONE 'America/Lima')::date - acc.fecha_compromiso)::integer
        ELSE COALESCE((acc.fecha_cierre - acc.fecha_compromiso)::integer, 0)
    END AS dias_atraso,
    CASE
        WHEN acc.estado_acc <> 'CERRADA_VERIFICADA'
             AND (CURRENT_TIMESTAMP AT TIME ZONE 'America/Lima')::date > acc.fecha_compromiso
        THEN TRUE
        ELSE FALSE
    END AS vencida,
    CASE
        WHEN acc.evidencia IS NOT NULL AND BTRIM(acc.evidencia) <> ''
        THEN TRUE
        ELSE FALSE
    END AS tiene_evidencia,
    CASE
        WHEN acc.id_responsable <> h.id_auditor
             AND (acc.id_verificador IS NULL OR acc.id_verificador <> acc.id_responsable)
        THEN TRUE
        ELSE FALSE
    END AS sod_cumplido
FROM auditoria_accioncorrectiva acc
INNER JOIN auditoria_hallazgo h ON h.id = acc.id_hallazgo
INNER JOIN auditoria_auditoria aud ON aud.id = h.auditoria_id;

-- 4. Vista_ActividadCriticaBitacora (Grano: 1 fila por evento crítico en bitácora - IND11)
CREATE OR REPLACE VIEW vista_actividadcriticabitacora AS
SELECT
    b.id AS bitacora_id,
    b.fecha_hora,
    b.usuario,
    b.rol,
    b.ip,
    b.entidad,
    b.pk_entidad,
    b.operacion,
    b.resultado
FROM bitacora_bitacoraoperacion b
WHERE b.resultado = 'BLOQUEADO_HTTP_403'
   OR b.operacion IN (
       'APROBACION',
       'APROBAR_TRATAMIENTO',
       'RECHAZAR_TRATAMIENTO',
       'CIERRE_VERIFICADO',
       'RECHAZAR_CIERRE',
       'VERIFICAR_CIERRE'
   );
"""

REVERSE_SQL = """
DROP VIEW IF EXISTS vista_actividadcriticabitacora;
DROP VIEW IF EXISTS vista_hallazgoaccion;
DROP VIEW IF EXISTS vista_efectividadcontrol;
DROP VIEW IF EXISTS vista_escenarioriesgovig;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("analitica", "0001_initial"),
        ("activos", "0002_initial"),
        ("riesgos", "0001_initial"),
        ("auditoria", "0002_initial"),
        ("bitacora", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
    ]
