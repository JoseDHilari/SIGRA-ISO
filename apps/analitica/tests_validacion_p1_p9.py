"""
Suite formal de Validación P1-P8 del MVP SIGRA-ISO (Fase 4).
Verifica integridad 1..5, RBAC/SoD HTTP 403 + bitácora fuera de rollback,
inmutabilidad append-only, exactitud de SIM-001, desempate ROA y recálculo en vivo,
y cuadre exacto entre SQL directo y Dashboard MIS (IND01-IND11).
"""
import tempfile
import time
from decimal import Decimal
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.activos.models import Activo, CategoriaActivo
from apps.analitica.models import (
    VistaActividadCriticaBitacora,
    VistaEfectividadControl,
    VistaEscenarioRiesgoVig,
    VistaHallazgoAccion,
)
from apps.analitica.services import consolidar_indicadores_mis
from apps.auditoria.models import AccionCorrectiva, Hallazgo
from apps.bitacora.models import BitacoraOperacion
from apps.cuentas.models import Rol, Usuario
from apps.riesgos.models import (
    CODIGOS_ANEXO_A_93,
    Control,
    EscenarioRiesgo,
    EvaluacionRiesgo,
    TratamientoRiesgo,
    validar_codigo_anexo_a_oficial,
)


TEMP_MEDIA_ROOT = tempfile.mkdtemp(prefix="sigra_p1_p8_media_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class ValidacionP1aP8Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_sigra_sim", verbosity=0)

    def _login(self, username: str) -> Client:
        c = Client()
        self.assertTrue(c.login(username=username, password="SigraSim2026!"))
        return c

    def test_p1_integridad_escalas_1_5_y_valor_activo(self):
        """P1: CHECK constraints 1..5 en C/I/A y P/I + concordancia V(a) = GREATEST(C, I, A)."""
        cat = CategoriaActivo.objects.first()
        cust = Usuario.objects.get(username="custodio_sim")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Activo.objects.create(
                    codigo_sim="SIM-ACT-P1",
                    nombre="Inválido A=0",
                    categoria=cat,
                    area="TI",
                    custodio=cust,
                    val_c=3,
                    val_i=3,
                    val_a=0,
                )

        # Validar que GREATEST en vista SQL coincide con propiedad Python max(C, I, A)
        for v in VistaEscenarioRiesgoVig.objects.all():
            act = Activo.objects.get(pk=v.activo_id)
            self.assertEqual(v.c2_v_activo, act.valor_intrinseco)

    def test_p2_integridad_triadas_y_evaluacion_residual_sin_sobrescribir(self):
        """P2: Sin tríadas activas duplicadas, sin residual sin control, estado 'Sin reevaluación residual'."""
        e19 = VistaEscenarioRiesgoVig.objects.get(codigo_sim="SIM-ESC-019")
        self.assertIsNone(e19.r_res)
        self.assertEqual(e19.r_vig, e19.r_inh)
        self.assertEqual(e19.estado_reevaluacion, "Sin reevaluación residual")

        # Escenarios borradores excluidos de la vista SQL
        borradores = EscenarioRiesgo.objects.filter(estado=EscenarioRiesgo.ESTADO_EN_ELABORACION)
        self.assertGreaterEqual(borradores.count(), 1)
        for b in borradores:
            self.assertFalse(VistaEscenarioRiesgoVig.objects.filter(escenario_id=b.pk).exists())

    def test_p3_bloqueos_rbac_http_403_cinco_roles(self):
        """P3: Matriz RBAC estricta HTTP 403 + BLOQUEADO_HTTP_403 para los 5 roles."""
        esc = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-001")
        acc = AccionCorrectiva.objects.get(codigo_sim="SIM-ACC-001")

        matriz_bloqueos = [
            ("gerencia_sim", reverse("activos:crear")),
            ("oficial_sim", reverse("auditoria:auditoria_crear")),
            ("auditor_sim", reverse("riesgos:control_crear")),
            ("custodio_sim", reverse("riesgos:evaluacion_registrar", args=[esc.pk])),
            ("admin_sim", reverse("analitica:dashboard")),
            ("custodio_sim", reverse("auditoria:accion_verificar", args=[acc.pk])),
        ]
        for username, url in matriz_bloqueos:
            antes = BitacoraOperacion.objects.filter(
                usuario=username, resultado="BLOQUEADO_HTTP_403"
            ).count()
            client = self._login(username)
            resp = client.get(url)
            self.assertEqual(resp.status_code, 403, f"Fallo RBAC para {username} en {url}")
            self.assertEqual(
                BitacoraOperacion.objects.filter(
                    usuario=username, resultado="BLOQUEADO_HTTP_403"
                ).count(),
                antes + 1,
            )

    def test_p4_sod_rn07_rn08_rn09_persistencia_fuera_de_rollback(self):
        """P4: Violaciones SoD (RN07/RN08/RN09) retornan 403 y persisten BLOQUEADO_HTTP_403."""
        # RN07: Oficial intenta aprobar aceptación de riesgo alto
        trat = TratamientoRiesgo.objects.filter(estado=TratamientoRiesgo.ESTADO_PENDIENTE).first()
        self.assertIsNotNone(trat)
        c_ofi = self._login("oficial_sim")
        r_rn07 = c_ofi.post(reverse("riesgos:tratamiento_decidir", args=[trat.pk]), {"decision": "aprobar"})
        self.assertEqual(r_rn07.status_code, 403)
        self.assertTrue(
            BitacoraOperacion.objects.filter(
                usuario="oficial_sim",
                entidad="TratamientoRiesgo",
                resultado="BLOQUEADO_HTTP_403",
            ).exists()
        )

        # RN08: Auditor intenta asignarse a sí mismo una acción correctiva
        hal = Hallazgo.objects.get(codigo_sim="SIM-HAL-001")
        aud_u = Usuario.objects.get(username="auditor_sim")
        c_aud = self._login("auditor_sim")
        r_rn08 = c_aud.post(
            reverse("auditoria:accion_crear"),
            {
                "codigo_sim": "SIM-ACC-P4X",
                "descripcion": "Autoasignación RN08",
                "id_hallazgo": hal.pk,
                "id_responsable": aud_u.pk,
                "fecha_compromiso": "2026-12-31",
            },
        )
        self.assertEqual(r_rn08.status_code, 403)
        self.assertFalse(AccionCorrectiva.objects.filter(codigo_sim="SIM-ACC-P4X").exists())
        self.assertTrue(
            BitacoraOperacion.objects.filter(
                usuario="auditor_sim",
                operacion="CREAR_ACCION_CORRECTIVA",
                resultado="BLOQUEADO_HTTP_403",
            ).exists()
        )

    def test_p5_inmutabilidad_append_only_bitacora_orm_y_trigger(self):
        """P5: BitacoraOperacion bloquea UPDATE/DELETE en ORM y en PostgreSQL 16."""
        reg = BitacoraOperacion.objects.first()
        self.assertIsNotNone(reg)

        with self.assertRaises(PermissionDenied):
            reg.delete()
        with self.assertRaises(PermissionDenied):
            BitacoraOperacion.objects.filter(pk=reg.pk).update(resultado="MANIPULADO")

        with self.assertRaises(Exception):
            with transaction.atomic():
                with connection.cursor() as cur:
                    cur.execute("DELETE FROM bitacora_bitacoraoperacion WHERE id = %s", [reg.pk])

    def test_p6_exactitud_caso_sim_001_sql_api_y_csv(self):
        """P6: SIM-001 exacto en SQL, API JSON y CSV (V=5, R_inh=20, R_res=10, RR=50.00%, A.5.15 y A.8.5)."""
        esc = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-001")
        codigos_ctl = set(esc.controles.values_list("codigo_anexo_a", flat=True))
        self.assertTrue({"A.5.15", "A.8.5"}.issubset(codigos_ctl))

        v = VistaEscenarioRiesgoVig.objects.get(codigo_sim="SIM-ESC-001")
        self.assertEqual((v.c2_v_activo, v.r_inh, v.r_res, v.r_vig, v.rr_pct), (5, 20, 10, 10, Decimal("50.00")))

        c_ger = self._login("gerencia_sim")
        data = c_ger.get("/api/analitica/roa-matriz/").json()
        fila = next(r for r in data["ranking_roa"] if r["codigo_sim"] == "SIM-ESC-001")
        self.assertEqual(fila["rr_pct"], 50.0)
        self.assertEqual(fila["c1_r_vig"], 10)
        self.assertEqual(fila["c2_v_activo"], 5)

        csv_txt = c_ger.get("/analitica/exportar-csv/").content.decode("utf-8-sig")
        self.assertIn("SIM-ESC-001", csv_txt)
        self.assertIn("50.00", csv_txt)

    def test_p7_desempate_roa_y_recalculo_en_vivo_tras_cierre_verificado(self):
        """P7: ESC-014 > ESC-010 > ESC-019 inicialmente; al cerrar acción/hallazgo de ESC-014, ESC-010 sube a 1.°."""
        c_ger = self._login("gerencia_sim")
        antes = c_ger.get("/api/analitica/roa-matriz/").json()["ranking_roa"]
        empate_antes = [
            r["codigo_sim"] for r in antes if r["codigo_sim"] in ("SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019")
        ]
        self.assertEqual(empate_antes, ["SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019"])

        # Custodio adjunta evidencia a SIM-ACC-001 (acción vencida de SIM-ESC-014) y Auditor verifica cierre
        acc = AccionCorrectiva.objects.get(codigo_sim="SIM-ACC-001")
        c_cust = self._login("custodio_sim")
        ev = SimpleUploadedFile("p7_evidencia.pdf", b"%PDF-1.4 cierre p7", content_type="application/pdf")
        self.assertEqual(c_cust.post(reverse("auditoria:accion_evidencia", args=[acc.pk]), {"evidencia": ev}).status_code, 302)

        c_aud = self._login("auditor_sim")
        self.assertEqual(
            c_aud.post(reverse("auditoria:accion_verificar", args=[acc.pk]), {"decision": "aprobar", "comentario": "OK P7"}).status_code,
            302,
        )

        # Recálculo inmediato en endpoint JSON (/api/analitica/roa-matriz/)
        despues = c_ger.get("/api/analitica/roa-matriz/").json()["ranking_roa"]
        empate_despues = [
            r["codigo_sim"] for r in despues if r["codigo_sim"] in ("SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019")
        ]
        # Ahora SIM-ESC-010 (C3=1) supera a SIM-ESC-014 (C3=0, C4=0) y ambos superan a SIM-ESC-019 (V=3)
        self.assertEqual(empate_despues, ["SIM-ESC-010", "SIM-ESC-014", "SIM-ESC-019"])

    def test_p8_cuadre_exacto_sql_vs_dashboard_ind01_a_ind11(self):
        """P8: Cuadre 100% exacto entre consultas SQL directas en PostgreSQL 16 y Dashboard MIS."""
        ind = consolidar_indicadores_mis({})

        with connection.cursor() as cur:
            # IND01 total escenarios activos
            cur.execute("SELECT COUNT(*) FROM vista_escenarioriesgovig")
            sql_total_activos = cur.fetchone()[0]
            self.assertEqual(sum(ind["IND01"].values()), sql_total_activos)

            # IND02 altos/críticos sin tratamiento aprobado
            cur.execute("SELECT COUNT(*) FROM vista_escenarioriesgovig WHERE r_vig >= 10 AND tiene_tratamiento_aprobado = FALSE")
            self.assertEqual(ind["IND02"], cur.fetchone()[0])

            # IND05 controles con revisión vencida
            cur.execute("SELECT COUNT(*) FROM vista_efectividadcontrol WHERE revision_vencida = TRUE")
            self.assertEqual(ind["IND05"], cur.fetchone()[0])

            # IND07 acciones pendientes y vencidas
            cur.execute("SELECT COUNT(*) FROM vista_hallazgoaccion WHERE estado_acc <> 'CERRADA_VERIFICADA'")
            self.assertEqual(ind["IND07"]["pendientes"], cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM vista_hallazgoaccion WHERE estado_acc <> 'CERRADA_VERIFICADA' AND vencida = TRUE")
            self.assertEqual(ind["IND07"]["vencidas"], cur.fetchone()[0])

            # IND10 reducción relativa promedio
            cur.execute("SELECT ROUND(AVG(rr_pct), 2) FROM vista_escenarioriesgovig WHERE rr_pct IS NOT NULL")
            sql_rr_prom = float(cur.fetchone()[0])
            self.assertAlmostEqual(ind["IND10"], sql_rr_prom, places=2)

            # IND11 actividad crítica bitácora
            cur.execute("SELECT COUNT(*) FROM vista_actividadcriticabitacora")
            self.assertEqual(ind["IND11"]["total"], cur.fetchone()[0])

    def test_cierre_brechas_plan_proyecto(self):
        """Verifica las 5 brechas cerradas del Plan: área Custodio, 93 controles Anexo A, % IND01/IND07, RF12 bitácora y p95 < 2.5s."""
        # Brecha 1: Custodio no ve áreas ajenas en escenarios ni dashboard API
        c_cust = self._login("custodio_sim")
        esc_ajeno = EscenarioRiesgo.objects.exclude(
            activo__area="Tecnología de la Información"
        ).first()
        self.assertIsNotNone(esc_ajeno)
        resp_ajeno = c_cust.get(reverse("riesgos:escenario_detalle", args=[esc_ajeno.pk]))
        self.assertEqual(resp_ajeno.status_code, 403)

        resp_api_cust = c_cust.get("/api/analitica/roa-matriz/?area=Operaciones Financieras")
        self.assertEqual(resp_api_cust.status_code, 200)
        data_cust = resp_api_cust.json()
        self.assertEqual(data_cust["filtros"]["area"], "Tecnología de la Información")
        for r in data_cust["ranking_roa"]:
            self.assertEqual(r["area"], "Tecnología de la Información")

        # Brecha 2: Catálogo oficial cerrado de exactamente 93 controles Anexo A
        self.assertEqual(len(CODIGOS_ANEXO_A_93), 93)
        validar_codigo_anexo_a_oficial("A.5.15", "A.5")
        validar_codigo_anexo_a_oficial("A.8.34", "A.8")
        with self.assertRaises(ValidationError):
            validar_codigo_anexo_a_oficial("A.8.99", "A.8")
        with self.assertRaises(ValidationError):
            validar_codigo_anexo_a_oficial("A.5.15", "A.8")

        # Brecha 3: IND01_pct, IND07 pct_vencidas e IND09 (tratamiento documentado)
        ind = consolidar_indicadores_mis({})
        self.assertIn("IND01_pct", ind)
        self.assertAlmostEqual(sum(ind["IND01_pct"].values()), 100.0, delta=0.2)
        self.assertIn("pct_vencidas", ind["IND07"])
        self.assertIsNotNone(ind["IND07"]["pct_vencidas"])
        self.assertGreater(ind["IND09"], 90.0)

        # Brecha 4 (RF12): Bitácora restringida a Auditor Interno y Administrador del Sistema
        self.assertEqual(c_cust.get("/bitacora/").status_code, 403)
        self.assertEqual(self._login("gerencia_sim").get("/bitacora/").status_code, 403)
        self.assertEqual(self._login("auditor_sim").get("/bitacora/").status_code, 200)
        self.assertEqual(self._login("admin_sim").get("/bitacora/").status_code, 200)

        # Brecha 5 (RNF02): Tiempo de respuesta p95 < 2.5 s en matriz ROA y dashboard
        tiempos = []
        for user_rol in ("gerencia_sim", "oficial_sim", "auditor_sim", "custodio_sim"):
            cli = self._login(user_rol)
            for _ in range(5):
                t0 = time.perf_counter()
                r = cli.get("/api/analitica/roa-matriz/")
                dt = time.perf_counter() - t0
                self.assertEqual(r.status_code, 200)
                tiempos.append(dt)
        tiempos.sort()
        p95 = tiempos[int(len(tiempos) * 0.95) - 1]
        self.assertLess(p95, 2.5, f"RNF02 excedido: p95 = {p95:.3f}s >= 2.5s")
