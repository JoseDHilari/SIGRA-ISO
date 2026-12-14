import tempfile
from datetime import timedelta
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import AccionCorrectiva, Hallazgo
from apps.bitacora.models import BitacoraOperacion
from apps.cuentas.models import Usuario
from apps.riesgos.models import EscenarioRiesgo, EvaluacionRiesgo, TratamientoRiesgo
from apps.riesgos.services import registrar_evaluacion


TEMP_MEDIA_ROOT = tempfile.mkdtemp(prefix="sigra_test_media_")


@override_settings(MEDIA_ROOT=TEMP_MEDIA_ROOT)
class Fase2SeguridadYTPSTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_sigra_sim", verbosity=0)

    def _login_como(self, username: str) -> Client:
        client = Client()
        ok = client.login(username=username, password="SigraSim2026!")
        self.assertTrue(ok, f"No se pudo autenticar como {username}")
        return client

    def test_rbac_matriz_403_y_registro_bitacora(self):
        """Toda violación RBAC devuelve HTTP 403 y registra BLOQUEADO_HTTP_403 en BitacoraOperacion."""
        esc = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-001")
        acc = AccionCorrectiva.objects.get(codigo_sim="SIM-ACC-001")

        casos_prohibidos = [
            ("gerencia_sim", reverse("activos:crear")),
            ("gerencia_sim", reverse("riesgos:evaluacion_registrar", args=[esc.pk])),
            ("oficial_sim", reverse("auditoria:hallazgo_crear")),
            ("auditor_sim", reverse("activos:crear")),
            ("auditor_sim", reverse("riesgos:escenario_crear")),
            ("custodio_sim", reverse("auditoria:accion_verificar", args=[acc.pk])),
            ("admin_sim", reverse("riesgos:escenario_crear")),
            ("admin_sim", reverse("auditoria:hallazgo_crear")),
        ]

        for username, url in casos_prohibidos:
            antes = BitacoraOperacion.objects.filter(
                usuario=username, resultado="BLOQUEADO_HTTP_403"
            ).count()
            client = self._login_como(username)
            resp = client.get(url)
            self.assertEqual(resp.status_code, 403, f"Se esperaba 403 para {username} en {url}")
            despues = BitacoraOperacion.objects.filter(
                usuario=username, resultado="BLOQUEADO_HTTP_403"
            ).count()
            self.assertEqual(
                despues,
                antes + 1,
                f"Faltó registro BLOQUEADO_HTTP_403 para {username} en {url}",
            )

    def test_rn05_rn06_evaluacion_residual_exige_control_y_preserva_inherente(self):
        """RN05/RN06: Residual sin control falla; con control no sobrescribe inherente y versiona historial."""
        oficial = Usuario.objects.get(username="oficial_sim")
        esc_sin_ctl = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-019")
        self.assertEqual(esc_sin_ctl.controles.count(), 0)

        with self.assertRaises(ValidationError):
            registrar_evaluacion(
                escenario=esc_sin_ctl,
                tipo_evaluacion=EvaluacionRiesgo.TIPO_RESIDUAL,
                probabilidad=2,
                impacto=3,
                justificacion="Intento residual sin control",
                actor=oficial,
            )

        esc_con_ctl = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-001")
        inh_antes = esc_con_ctl.evaluaciones.get(tipo_evaluacion="INHERENTE", vigente=True)
        nueva_res = registrar_evaluacion(
            escenario=esc_con_ctl,
            tipo_evaluacion=EvaluacionRiesgo.TIPO_RESIDUAL,
            probabilidad=2,
            impacto=4,
            justificacion="Nueva reevaluación tras endurecimiento de MFA",
            actor=oficial,
        )
        self.assertEqual(nueva_res.puntaje, 8)
        self.assertTrue(nueva_res.vigente)
        # La inherente sigue intacta y vigente
        inh_despues = esc_con_ctl.evaluaciones.get(tipo_evaluacion="INHERENTE", vigente=True)
        self.assertEqual(inh_antes.pk, inh_despues.pk)
        self.assertEqual(inh_despues.puntaje, 20)
        # Solo hay 1 residual vigente, la anterior pasó a historial
        self.assertEqual(
            esc_con_ctl.evaluaciones.filter(tipo_evaluacion="RESIDUAL", vigente=True).count(), 1
        )
        self.assertGreaterEqual(
            esc_con_ctl.evaluaciones.filter(tipo_evaluacion="RESIDUAL", vigente=False).count(), 1
        )

    def test_rn07_aceptacion_riesgo_alto_solo_aprobada_por_gerencia(self):
        """RN07: ACEPTAR con R_vig >= 10 queda pendiente; solo Gerencia General puede aprobar."""
        esc = EscenarioRiesgo.objects.get(codigo_sim="SIM-ESC-014")  # R_vig = 12
        custodio = Usuario.objects.get(username="custodio_sim")

        client_oficial = self._login_como("oficial_sim")
        resp = client_oficial.post(
            reverse("riesgos:tratamiento_crear"),
            {
                "escenario": esc.pk,
                "tipo_tratamiento": TratamientoRiesgo.TIPO_ACEPTAR,
                "descripcion": "Solicitud de aceptación temporal por ventana de despliegue",
                "responsable": custodio.pk,
                "fecha_objetivo": (timezone.localdate() + timedelta(days=30)).isoformat(),
            },
        )
        self.assertEqual(resp.status_code, 302)
        trat = TratamientoRiesgo.objects.filter(
            escenario=esc, tipo_tratamiento=TratamientoRiesgo.TIPO_ACEPTAR
        ).latest("id")
        self.assertEqual(trat.estado, TratamientoRiesgo.ESTADO_PENDIENTE)
        self.assertFalse(trat.aprobado_gerencia)

        # Oficial intenta aprobar -> 403 + bitácora
        antes_403 = BitacoraOperacion.objects.filter(
            usuario="oficial_sim", resultado="BLOQUEADO_HTTP_403"
        ).count()
        resp_403 = client_oficial.post(
            reverse("riesgos:tratamiento_decidir", args=[trat.pk]),
            {"decision": "aprobar"},
        )
        self.assertEqual(resp_403.status_code, 403)
        self.assertEqual(
            BitacoraOperacion.objects.filter(
                usuario="oficial_sim", resultado="BLOQUEADO_HTTP_403"
            ).count(),
            antes_403 + 1,
        )

        # Gerencia General aprueba -> éxito
        client_gerencia = self._login_como("gerencia_sim")
        resp_ok = client_gerencia.post(
            reverse("riesgos:tratamiento_decidir", args=[trat.pk]),
            {"decision": "aprobar"},
        )
        self.assertEqual(resp_ok.status_code, 302)
        trat.refresh_from_db()
        self.assertEqual(trat.estado, TratamientoRiesgo.ESTADO_APROBADO)
        self.assertTrue(trat.aprobado_gerencia)
        self.assertEqual(trat.aprobado_por.username, "gerencia_sim")

    def test_rn08_sod_auditor_no_puede_ser_responsable_de_accion(self):
        """RN08: Asignar al Auditor Interno como responsable devuelve HTTP 403 y persiste en bitácora."""
        hal = Hallazgo.objects.get(codigo_sim="SIM-HAL-001")
        auditor = Usuario.objects.get(username="auditor_sim")
        client_aud = self._login_como("auditor_sim")

        antes_403 = BitacoraOperacion.objects.filter(
            usuario="auditor_sim", resultado="BLOQUEADO_HTTP_403"
        ).count()
        resp = client_aud.post(
            reverse("auditoria:accion_crear"),
            {
                "codigo_sim": "SIM-ACC-999",
                "descripcion": "Intento de autoasignación prohibida por RN08",
                "id_hallazgo": hal.pk,
                "id_responsable": auditor.pk,
                "fecha_compromiso": (timezone.localdate() + timedelta(days=15)).isoformat(),
            },
        )
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(AccionCorrectiva.objects.filter(codigo_sim="SIM-ACC-999").exists())
        self.assertEqual(
            BitacoraOperacion.objects.filter(
                usuario="auditor_sim", resultado="BLOQUEADO_HTTP_403"
            ).count(),
            antes_403 + 1,
        )

    def test_rn09_flujo_evidencia_y_cierre_verificado_con_sod(self):
        """RN09: Sin evidencia no cierra; Custodio no puede autocerrar; con evidencia Auditor verifica."""
        acc = AccionCorrectiva.objects.get(codigo_sim="SIM-ACC-001")
        self.assertEqual(str(acc.evidencia), "")

        # 1. Auditor intenta cerrar SIN evidencia -> bloqueado (no cambia a CERRADA_VERIFICADA)
        client_aud = self._login_como("auditor_sim")
        resp_sin_ev = client_aud.post(
            reverse("auditoria:accion_verificar", args=[acc.pk]),
            {"decision": "aprobar", "comentario": "Intento sin evidencia"},
        )
        self.assertEqual(resp_sin_ev.status_code, 302)
        acc.refresh_from_db()
        self.assertNotEqual(acc.estado_acc, AccionCorrectiva.ESTADO_CERRADA_VERIFICADA)

        # 2. Custodio adjunta evidencia
        client_cust = self._login_como("custodio_sim")
        archivo = SimpleUploadedFile("evidencia_sim001.pdf", b"%PDF-1.4 contenido simulado", content_type="application/pdf")
        resp_ev = client_cust.post(
            reverse("auditoria:accion_evidencia", args=[acc.pk]),
            {"evidencia": archivo},
        )
        self.assertEqual(resp_ev.status_code, 302)
        acc.refresh_from_db()
        self.assertEqual(acc.estado_acc, AccionCorrectiva.ESTADO_PENDIENTE_VERIFICACION)
        self.assertTrue(bool(acc.evidencia))

        # 3. Custodio intenta autocerrar -> HTTP 403 + bitácora
        antes_403 = BitacoraOperacion.objects.filter(
            usuario="custodio_sim", resultado="BLOQUEADO_HTTP_403"
        ).count()
        resp_autocierre = client_cust.post(
            reverse("auditoria:accion_verificar", args=[acc.pk]),
            {"decision": "aprobar"},
        )
        self.assertEqual(resp_autocierre.status_code, 403)
        self.assertEqual(
            BitacoraOperacion.objects.filter(
                usuario="custodio_sim", resultado="BLOQUEADO_HTTP_403"
            ).count(),
            antes_403 + 1,
        )

        # 4. Auditor Interno verifica cierre con evidencia -> CERRADA_VERIFICADA
        resp_ok = client_aud.post(
            reverse("auditoria:accion_verificar", args=[acc.pk]),
            {"decision": "aprobar", "comentario": "Evidencia conforme ISO 27001"},
        )
        self.assertEqual(resp_ok.status_code, 302)
        acc.refresh_from_db()
        self.assertEqual(acc.estado_acc, AccionCorrectiva.ESTADO_CERRADA_VERIFICADA)
        self.assertEqual(acc.id_verificador.username, "auditor_sim")
        self.assertIsNotNone(acc.fecha_cierre)
