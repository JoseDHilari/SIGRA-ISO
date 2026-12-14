from decimal import Decimal
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.utils import InternalError, ProgrammingError
from django.test import TestCase

from apps.activos.models import Activo, CategoriaActivo
from apps.analitica.models import (
    VistaActividadCriticaBitacora,
    VistaEfectividadControl,
    VistaEscenarioRiesgoVig,
    VistaHallazgoAccion,
)
from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo
from apps.bitacora.models import BitacoraOperacion
from apps.bitacora.services import registrar_bitacora
from apps.cuentas.models import Rol, Usuario
from apps.riesgos.models import (
    Amenaza,
    Control,
    EscenarioRiesgo,
    EvaluacionRiesgo,
    Vulnerabilidad,
)


class Fase1BaseDatosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_sigra_sim", verbosity=0)

    def test_seed_idempotente_y_conteos_exactos(self):
        """Ejecutar seed_sigra_sim dos veces debe mantener exactamente los conteos del SPEC."""
        call_command("seed_sigra_sim", verbosity=0)

        self.assertEqual(Rol.objects.count(), 5)
        self.assertEqual(Usuario.objects.count(), 5)
        self.assertEqual(CategoriaActivo.objects.count(), 5)
        self.assertEqual(Activo.objects.count(), 30)
        self.assertEqual(Control.objects.count(), 60)
        self.assertEqual(EscenarioRiesgo.objects.count(), 45)
        self.assertEqual(Auditoria.objects.count(), 4)
        self.assertEqual(Hallazgo.objects.count(), 25)
        self.assertEqual(AccionCorrectiva.objects.count(), 40)

        # Todos los activos cumplen con 6 por categoría y prefijo SIM-
        for cat in CategoriaActivo.objects.all():
            self.assertEqual(cat.activos.count(), 6)
        self.assertFalse(Activo.objects.exclude(codigo_sim__startswith="SIM-").exists())

    def test_check_constraints_cia_y_evaluacion_1_5(self):
        """RN01/RN02: PostgreSQL debe rechazar valores fuera de 1..5 y justificación vacía."""
        cat = CategoriaActivo.objects.first()
        custodio = Usuario.objects.get(username="custodio_sim")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Activo.objects.create(
                    codigo_sim="SIM-ACT-BAD1",
                    nombre="Activo Inválido C=6",
                    categoria=cat,
                    area="TI",
                    custodio=custodio,
                    val_c=6,
                    val_i=3,
                    val_a=3,
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Activo.objects.create(
                    codigo_sim="SIM-ACT-BAD2",
                    nombre="Activo Inválido I=0",
                    categoria=cat,
                    area="TI",
                    custodio=custodio,
                    val_c=3,
                    val_i=0,
                    val_a=3,
                )

        esc = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-042")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EvaluacionRiesgo.objects.create(
                    escenario=esc,
                    tipo_evaluacion=EvaluacionRiesgo.TIPO_INHERENTE,
                    probabilidad=6,
                    impacto=3,
                    justificacion="Probabilidad fuera de rango",
                    vigente=True,
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EvaluacionRiesgo.objects.create(
                    escenario=esc,
                    tipo_evaluacion=EvaluacionRiesgo.TIPO_INHERENTE,
                    probabilidad=3,
                    impacto=3,
                    justificacion="",
                    vigente=True,
                )

    def test_unique_constraints_parciales_escenario_y_evaluacion(self):
        """No permite duplicar tríadas activas ni dos evaluaciones vigentes del mismo tipo."""
        esc1 = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-001")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EscenarioRiesgo.objects.create(
                    codigo_sim="SIM-ESC-DUP",
                    nombre="Duplicado activo",
                    activo=esc1.activo,
                    amenaza=esc1.amenaza,
                    vulnerabilidad=esc1.vulnerabilidad,
                    estado=EscenarioRiesgo.ESTADO_ACTIVO,
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                EvaluacionRiesgo.objects.create(
                    escenario=esc1,
                    tipo_evaluacion=EvaluacionRiesgo.TIPO_INHERENTE,
                    probabilidad=3,
                    impacto=3,
                    justificacion="Segunda inherente vigente prohibida",
                    vigente=True,
                )

    def test_bitacora_inmutable_orm_y_sql(self):
        """RN12: BitacoraOperacion rechaza UPDATE y DELETE tanto en ORM como en SQL directo."""
        reg = registrar_bitacora(
            usuario="admin_sim",
            rol=Rol.ADMINISTRADOR_SISTEMA,
            ip="127.0.0.1",
            entidad="PruebaRN12",
            pk_entidad="1",
            operacion="TEST",
            resultado="EXITO",
        )

        # Bloqueo ORM save() / delete() / queryset.update() / queryset.delete()
        reg.resultado = "ALTERADO"
        with self.assertRaises(PermissionDenied):
            reg.save()
        with self.assertRaises(PermissionDenied):
            reg.delete()
        with self.assertRaises(PermissionDenied):
            BitacoraOperacion.objects.filter(pk=reg.pk).update(resultado="ALTERADO")
        with self.assertRaises(PermissionDenied):
            BitacoraOperacion.objects.filter(pk=reg.pk).delete()

        # Bloqueo PostgreSQL 16 (trigger append-only)
        with self.assertRaises((InternalError, ProgrammingError, Exception)):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE bitacora_bitacoraoperacion SET resultado = 'HACK' WHERE id = %s",
                        [reg.pk],
                    )

        with self.assertRaises((InternalError, ProgrammingError, Exception)):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "DELETE FROM bitacora_bitacoraoperacion WHERE id = %s",
                        [reg.pk],
                    )

    def test_vistas_sql_grano_explicito_sin_fan_trap(self):
        """Las 4 vistas SQL mantienen grano 1:1 sin duplicaciones por joins N:M."""
        activos_count = EscenarioRiesgo.objects.filter(estado=EscenarioRiesgo.ESTADO_ACTIVO).count()
        self.assertEqual(VistaEscenarioRiesgoVig.objects.count(), activos_count)
        # Borradores EN_ELABORACION excluidos
        self.assertFalse(VistaEscenarioRiesgoVig.objects.filter(codigo_sim="SIM-ESC-043").exists())

        self.assertEqual(VistaEfectividadControl.objects.count(), 60)
        self.assertEqual(VistaHallazgoAccion.objects.count(), 40)
        self.assertGreaterEqual(VistaActividadCriticaBitacora.objects.count(), 3)

    def test_caso_sim_001_y_desempate_roa_en_vista_sql(self):
        """Verifica exactitud de SIM-001 (RR=50.00%) y desempate ROA (ESC-014 > ESC-010 > ESC-019)."""
        sim001 = VistaEscenarioRiesgoVig.objects.get(codigo_sim="SIM-ESC-001")
        self.assertEqual(sim001.c2_v_activo, 5)
        self.assertEqual(sim001.r_inh, 20)
        self.assertEqual(sim001.r_res, 10)
        self.assertEqual(sim001.r_vig, 10)
        self.assertEqual(sim001.rr_pct, Decimal("50.00"))
        self.assertEqual(sim001.controles_vinculados, 2)

        empatados = list(
            VistaEscenarioRiesgoVig.objects.filter(
                codigo_sim__in=["SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019"]
            ).order_by("-c1_r_vig", "-c2_v_activo", "-c3_s_hall", "-c4_n_venc", "-c5_d_antig")
        )
        self.assertEqual(
            [e.codigo_sim for e in empatados],
            ["SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019"],
        )

        e14, e10, e19 = empatados
        self.assertEqual((e14.c1_r_vig, e14.c2_v_activo, e14.c3_s_hall, e14.c4_n_venc, e14.c5_d_antig), (12, 5, 2, 1, 45))
        self.assertEqual((e10.c1_r_vig, e10.c2_v_activo, e10.c3_s_hall, e10.c4_n_venc, e10.c5_d_antig), (12, 5, 1, 0, 60))
        self.assertEqual((e19.c1_r_vig, e19.c2_v_activo, e19.c3_s_hall, e19.c4_n_venc, e19.c5_d_antig), (12, 3, 0, 0, 90))
        self.assertEqual(e19.estado_reevaluacion, "Sin reevaluación residual")
        self.assertIsNone(e19.r_res)


class Fase3DSSyMISTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_sigra_sim", verbosity=0)

    def _login_como(self, username: str):
        ok = self.client.login(username=username, password="SigraSim2026!")
        self.assertTrue(ok)

    def test_dashboard_y_api_json_roa_matriz(self):
        """API JSON devuelve IND01-IND11, matriz 5x5, alertas y desempate ROA exacto."""
        self._login_como("gerencia_sim")

        resp_html = self.client.get("/analitica/dashboard/")
        self.assertEqual(resp_html.status_code, 200)
        self.assertContains(resp_html, "Dashboard Gerencial (MIS)")

        resp_api = self.client.get("/api/analitica/roa-matriz/")
        self.assertEqual(resp_api.status_code, 200)
        data = resp_api.json()

        ind = data["indicadores"]
        for k in ("IND01", "IND02", "IND03", "IND04", "IND05", "IND06", "IND07", "IND08", "IND09", "IND10", "IND11"):
            self.assertIn(k, ind)

        # Cuadre IND01 vs VistaEscenarioRiesgoVig
        suma_zonas = sum(ind["IND01"].values())
        self.assertEqual(suma_zonas, VistaEscenarioRiesgoVig.objects.count())

        # Matriz 5x5 tiene 25 celdas
        self.assertEqual(len(data["matriz_5x5"]["celdas"]), 25)

        # Desempate ROA en API JSON
        ranking = data["ranking_roa"]
        codigos_empate = [r["codigo_sim"] for r in ranking if r["codigo_sim"] in ("SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019")]
        self.assertEqual(codigos_empate, ["SIM-ESC-014", "SIM-ESC-010", "SIM-ESC-019"])

        sim001 = next(r for r in ranking if r["codigo_sim"] == "SIM-ESC-001")
        self.assertEqual(sim001["rr_pct"], 50.0)

    def test_denominador_cero_muestra_no_aplicable(self):
        """Ante filtros sin registros, IND08/IND09/IND10 muestran 'No aplicable (sin casos en el periodo)'."""
        self._login_como("gerencia_sim")
        resp = self.client.get("/api/analitica/roa-matriz/?area=AREA_INEXISTENTE")
        self.assertEqual(resp.status_code, 200)
        ind = resp.json()["indicadores"]
        self.assertEqual(ind["IND08_texto"], "No aplicable (sin casos en el periodo)")
        self.assertEqual(ind["IND09_texto"], "No aplicable (sin casos en el periodo)")
        self.assertEqual(ind["IND10_texto"], "No aplicable (sin casos en el periodo)")

    def test_exportar_csv_trazable_y_bitacora(self):
        """Exportar CSV incluye metadatos de trazabilidad, IND01-IND11, ROA y registra evento en bitácora."""
        self._login_como("gerencia_sim")
        antes = BitacoraOperacion.objects.filter(operacion="EXPORTAR_CSV_MIS").count()

        resp = self.client.get("/analitica/exportar-csv/?trimestre=2026-Q2")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp["Content-Type"])
        contenido = resp.content.decode("utf-8-sig")
        self.assertIn("Usuario emisor,gerencia_sim", contenido)
        self.assertIn("trimestre=2026-Q2", contenido)
        self.assertIn("SIM-ESC-014", contenido)
        self.assertIn("IND10", contenido)

        despues = BitacoraOperacion.objects.filter(operacion="EXPORTAR_CSV_MIS").count()
        self.assertEqual(despues, antes + 1)

    def test_admin_sistema_bloqueado_403_en_dashboard(self):
        """Administrador del Sistema no tiene acceso operativo al Dashboard MIS (HTTP 403 + bitácora)."""
        self._login_como("admin_sim")
        resp = self.client.get("/analitica/dashboard/")
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(
            BitacoraOperacion.objects.filter(
                usuario="admin_sim",
                entidad="DashboardMIS",
                resultado="BLOQUEADO_HTTP_403",
            ).exists()
        )
