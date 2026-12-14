"""
Semilla determinista e idempotente para SIGRA-ISO (Cooperativa Fortaleza - Datos 100% SIM-).
Uso: python manage.py seed_sigra_sim
"""
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.activos.models import Activo, CategoriaActivo
from apps.auditoria.models import AccionCorrectiva, Auditoria, Hallazgo
from apps.bitacora.models import BitacoraOperacion
from apps.bitacora.services import registrar_bitacora, registrar_bloqueo_403
from apps.cuentas.models import Rol, Usuario
from apps.riesgos.models import (
    Amenaza,
    Control,
    EscenarioControl,
    EscenarioRiesgo,
    EvaluacionRiesgo,
    TratamientoRiesgo,
    Vulnerabilidad,
)


PASSWORD_SIM = "SigraSim2026!"


class Command(BaseCommand):
    help = "Carga datos sintéticos deterministas (prefijo SIM-) para el MVP SIGRA-ISO de forma idempotente."

    @transaction.atomic
    def handle(self, *args, **options):
        hoy = timezone.localdate()

        roles = self._seed_roles()
        usuarios = self._seed_usuarios(roles)
        categorias = self._seed_categorias()
        activos = self._seed_activos(categorias, usuarios)
        amenazas = self._seed_amenazas()
        vulnerabilidades = self._seed_vulnerabilidades()
        controles = self._seed_controles(usuarios, hoy)
        escenarios = self._seed_escenarios(
            activos, amenazas, vulnerabilidades, controles, usuarios, hoy
        )
        auditorias = self._seed_auditorias(usuarios, hoy)
        hallazgos = self._seed_hallazgos(auditorias, controles, escenarios, usuarios, hoy)
        acciones = self._seed_acciones(hallazgos, usuarios, hoy)
        self._seed_bitacora_inicial(usuarios)

        self.stdout.write(
            self.style.SUCCESS(
                "Semilla SIGRA-ISO completada con éxito:\n"
                f"  - Usuarios: {len(usuarios)}\n"
                f"  - Categorías: {len(categorias)}\n"
                f"  - Activos: {len(activos)}\n"
                f"  - Controles Anexo A: {len(controles)}\n"
                f"  - Escenarios de riesgo: {len(escenarios)}\n"
                f"  - Auditorías: {len(auditorias)}\n"
                f"  - Hallazgos: {len(hallazgos)}\n"
                f"  - Acciones correctivas: {len(acciones)}"
            )
        )

    def _seed_roles(self) -> dict[str, Rol]:
        datos = [
            (
                Rol.GERENCIA_GENERAL,
                "Gerencia General",
                "Consulta dashboard, filtra IND01-IND11, exporta CSV y aprueba/rechaza aceptación de riesgos Altos o Críticos.",
            ),
            (
                Rol.OFICIAL_SEGURIDAD,
                "Oficial de Seguridad",
                "Gestiona activos C-I-A, escenarios de riesgo, evaluaciones inherente/residual, controles Anexo A y tratamientos.",
            ),
            (
                Rol.AUDITOR_INTERNO,
                "Auditor Interno",
                "Planifica auditorías, registra hallazgos, revisa evidencias y aprueba o rechaza cierre de acciones correctivas.",
            ),
            (
                Rol.JEFE_TI_CUSTODIO,
                "Jefe de TI / Custodio",
                "Registra activos bajo custodia, consulta riesgos asignados, ejecuta acciones correctivas y adjunta evidencias.",
            ),
            (
                Rol.ADMINISTRADOR_SISTEMA,
                "Administrador del Sistema",
                "Gestiona cuentas, roles, catálogos base y respaldos del sistema.",
            ),
        ]
        roles = {}
        for codigo, nombre, desc in datos:
            rol, _ = Rol.objects.update_or_create(
                codigo=codigo,
                defaults={"nombre": nombre, "descripcion": desc},
            )
            roles[codigo] = rol
        return roles

    def _seed_usuarios(self, roles: dict[str, Rol]) -> dict[str, Usuario]:
        specs = [
            ("gerencia_sim", "Gerencia", "Fortaleza", "gerencia.sim@fortaleza.sim", Rol.GERENCIA_GENERAL, "Gerencia General", False, False),
            ("oficial_sim", "Oficial", "Seguridad", "oficial.sim@fortaleza.sim", Rol.OFICIAL_SEGURIDAD, "Seguridad de la Información", False, False),
            ("auditor_sim", "Auditor", "Interno", "auditor.sim@fortaleza.sim", Rol.AUDITOR_INTERNO, "Auditoría Interna", False, False),
            ("custodio_sim", "Jefe TI", "Custodio", "custodio.sim@fortaleza.sim", Rol.JEFE_TI_CUSTODIO, "Tecnología de la Información", False, False),
            ("admin_sim", "Admin", "Sistema", "admin.sim@fortaleza.sim", Rol.ADMINISTRADOR_SISTEMA, "Administración de Sistemas", True, True),
        ]
        usuarios = {}
        for username, first_name, last_name, email, rol_cod, area, is_staff, is_super in specs:
            user, created = Usuario.objects.get_or_create(
                username=username,
                defaults={
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                    "rol": roles[rol_cod],
                    "area": area,
                    "is_staff": is_staff,
                    "is_superuser": is_super,
                },
            )
            if created:
                user.set_password(PASSWORD_SIM)
                user.save()
            else:
                changed = False
                if user.rol_id != roles[rol_cod].id:
                    user.rol = roles[rol_cod]
                    changed = True
                if user.area != area:
                    user.area = area
                    changed = True
                if changed:
                    user.save()
            usuarios[rol_cod] = user
        return usuarios

    def _seed_categorias(self) -> list[CategoriaActivo]:
        datos = [
            ("CAT-DAT", "Bases de Datos", "Repositorios transaccionales y analíticos críticos."),
            ("CAT-APP", "Aplicaciones", "Sistemas core, canales digitales y aplicaciones internas."),
            ("CAT-INF", "Infraestructura", "Servidores físicos, virtuales y servicios de correo."),
            ("CAT-RED", "Redes y Comunicaciones", "Firewalls, enlaces WAN, switches y VPN."),
            ("CAT-PER", "Equipos y Periféricos", "Estaciones de trabajo, terminales y equipos auxiliares."),
        ]
        categorias = []
        for codigo, nombre, desc in datos:
            cat, _ = CategoriaActivo.objects.update_or_create(
                codigo=codigo,
                defaults={"nombre": nombre, "descripcion": desc},
            )
            categorias.append(cat)
        return categorias

    def _seed_activos(
        self,
        categorias: list[CategoriaActivo],
        usuarios: dict[str, Usuario],
    ) -> dict[str, Activo]:
        custodio = usuarios[Rol.JEFE_TI_CUSTODIO]
        # 30 activos: 6 por cada una de las 5 categorías
        especificaciones = [
            # Categoría 0: Bases de Datos (001-006)
            ("SIM-ACT-001", "BD Core Financiero", 0, "Operaciones Financieras", 5, 5, 4),
            ("SIM-ACT-002", "BD Créditos y Cobranzas", 0, "Créditos", 5, 5, 4),
            ("SIM-ACT-003", "BD Socios y Aportes", 0, "Operaciones Financieras", 5, 4, 4),
            ("SIM-ACT-004", "BD Contabilidad General", 0, "Contabilidad", 4, 5, 4),
            ("SIM-ACT-005", "BD Reportería SBS Simulada", 0, "Cumplimiento", 4, 4, 3),
            ("SIM-ACT-006", "BD Histórica de Respaldos", 0, "Tecnología de la Información", 4, 4, 4),
            # Categoría 1: Aplicaciones (007-012)
            ("SIM-ACT-007", "API Banca Móvil", 1, "Canales Digitales", 5, 5, 5),
            ("SIM-ACT-008", "Sistema Core Cooperativo", 1, "Operaciones Financieras", 5, 5, 5),
            ("SIM-ACT-009", "Portal Web de Socios", 1, "Canales Digitales", 4, 4, 4),
            ("SIM-ACT-010", "Módulo de Caja y Ventanilla", 1, "Operaciones Financieras", 4, 5, 4),
            ("SIM-ACT-011", "Sistema de Planillas y RRHH", 1, "Recursos Humanos", 4, 3, 3),
            ("SIM-ACT-012", "Sistema de Mesa de Ayuda TI", 1, "Tecnología de la Información", 3, 3, 3),
            # Categoría 2: Infraestructura (013-018)
            ("SIM-ACT-013", "Servidor de Correo", 2, "Tecnología de la Información", 5, 4, 4),
            ("SIM-ACT-014", "Clúster de Virtualización Principal", 2, "Tecnología de la Información", 5, 5, 5),
            ("SIM-ACT-015", "Servidor de Directorio Activo", 2, "Tecnología de la Información", 5, 5, 5),
            ("SIM-ACT-016", "Servidor de Archivos Institucional", 2, "Administración", 4, 4, 3),
            ("SIM-ACT-017", "Servidor de Respaldos Locales", 2, "Tecnología de la Información", 4, 5, 4),
            ("SIM-ACT-018", "Servidor de Pruebas QA", 2, "Tecnología de la Información", 2, 2, 2),
            # Categoría 3: Redes y Comunicaciones (019-024)
            ("SIM-ACT-019", "Firewall Perimetral Principal", 3, "Tecnología de la Información", 5, 5, 5),
            ("SIM-ACT-020", "Switch Core Sede Central Puno", 3, "Tecnología de la Información", 4, 4, 5),
            ("SIM-ACT-021", "Enlace Dedicado Agencias", 3, "Operaciones Financieras", 4, 4, 5),
            ("SIM-ACT-022", "Concentrador VPN Corporativo", 3, "Tecnología de la Información", 5, 4, 4),
            ("SIM-ACT-023", "Red Wi-Fi Corporativa", 3, "Administración", 3, 3, 3),
            ("SIM-ACT-024", "Central Telefónica VoIP", 3, "Atención al Socio", 2, 3, 3),
            # Categoría 4: Equipos y Periféricos (025-030)
            ("SIM-ACT-025", "Equipos de Imprenta", 4, "Administración", 2, 2, 3),
            ("SIM-ACT-026", "Estaciones de Trabajo Ventanilla", 4, "Operaciones Financieras", 4, 4, 4),
            ("SIM-ACT-027", "Laptops Gerencia y Jefaturas", 4, "Gerencia General", 4, 4, 3),
            ("SIM-ACT-028", "Terminales POS Simulados", 4, "Canales Digitales", 4, 4, 4),
            ("SIM-ACT-029", "Escáneres de Documentos de Socios", 4, "Créditos", 3, 3, 2),
            ("SIM-ACT-030", "Equipos de Control Biométrico", 4, "Recursos Humanos", 3, 3, 3),
        ]
        activos = {}
        for codigo, nombre, cat_idx, area, c, i, a in especificaciones:
            act, _ = Activo.objects.update_or_create(
                codigo_sim=codigo,
                defaults={
                    "nombre": nombre,
                    "descripcion": f"Activo sintético {nombre} de Cooperativa Fortaleza (Puno).",
                    "categoria": categorias[cat_idx],
                    "area": area,
                    "custodio": custodio,
                    "val_c": c,
                    "val_i": i,
                    "val_a": a,
                    "activo": True,
                },
            )
            activos[codigo] = act
        return activos

    def _seed_amenazas(self) -> list[Amenaza]:
        datos = [
            ("AMZ-01", "Acceso no autorizado a datos sensibles", "Ataque deliberado"),
            ("AMZ-02", "Inyección SQL o explotación de API", "Ataque deliberado"),
            ("AMZ-03", "Ransomware y cifrado malicioso", "Código malicioso"),
            ("AMZ-04", "Phishing y suplantación de identidad", "Ingeniería social"),
            ("AMZ-05", "Denegación de servicio (DoS/DDoS)", "Ataque deliberado"),
            ("AMZ-06", "Fuga o exfiltración de información", "Compromiso de datos"),
            ("AMZ-07", "Falla de hardware o almacenamiento", "Falla técnica"),
            ("AMZ-08", "Error de configuración de seguridad", "Error humano"),
            ("AMZ-09", "Corte de energía o interrupción de enlace", "Entorno físico"),
            ("AMZ-10", "Uso indebido de privilegios administrativos", "Amenaza interna"),
            ("AMZ-11", "Interceptación de tráfico de red", "Ataque de red"),
            ("AMZ-12", "Destrucción o pérdida de respaldos", "Falla operativa"),
        ]
        amenazas = []
        for codigo, nombre, tipo in datos:
            amz, _ = Amenaza.objects.update_or_create(
                codigo=codigo,
                defaults={
                    "nombre": nombre,
                    "tipo": tipo,
                    "fuente_referencia": "MAGERIT v3.0 / NIST SP 800-30",
                    "descripcion": f"Amenaza catalogada: {nombre}.",
                },
            )
            amenazas.append(amz)
        return amenazas

    def _seed_vulnerabilidades(self) -> list[Vulnerabilidad]:
        datos = [
            ("VUL-01", "Ausencia de autenticación multifactor (MFA)"),
            ("VUL-02", "Control de acceso excesivo sin mínimo privilegio"),
            ("VUL-03", "Falta de cifrado en reposo o tránsito"),
            ("VUL-04", "Parches de seguridad desactualizados"),
            ("VUL-05", "Validación insuficiente de entradas en APIs"),
            ("VUL-06", "Políticas débiles de contraseñas y bloqueo"),
            ("VUL-07", "Monitoreo y registros de auditoría incompletos"),
            ("VUL-08", "Pruebas de restauración de respaldos no periódicas"),
            ("VUL-09", "Segmentación de red insuficiente"),
            ("VUL-10", "Capacitación insuficiente contra phishing"),
            ("VUL-11", "Falta de redundancia eléctrica o de enlace"),
            ("VUL-12", "Mantenimiento preventivo sin programación formal"),
        ]
        vuls = []
        for codigo, nombre in datos:
            vul, _ = Vulnerabilidad.objects.update_or_create(
                codigo=codigo,
                defaults={"nombre": nombre, "descripcion": f"Vulnerabilidad: {nombre}."},
            )
            vuls.append(vul)
        return vuls

    def _seed_controles(
        self,
        usuarios: dict[str, Usuario],
        hoy,
    ) -> dict[str, Control]:
        responsable = usuarios[Rol.JEFE_TI_CUSTODIO]
        # 60 controles del Anexo A (15 por cada dominio A.5, A.6, A.7, A.8)
        anexo_catalogo = [
            # A.5 Organizacionales (15)
            ("A.5.1", "A.5", "Políticas para la seguridad de la información"),
            ("A.5.2", "A.5", "Roles y responsabilidades en seguridad"),
            ("A.5.3", "A.5", "Segregación de funciones"),
            ("A.5.7", "A.5", "Inteligencia de amenazas"),
            ("A.5.9", "A.5", "Inventario de información y otros activos"),
            ("A.5.10", "A.5", "Uso aceptable de información y activos"),
            ("A.5.12", "A.5", "Clasificación de la información"),
            ("A.5.15", "A.5", "Control de acceso"),
            ("A.5.16", "A.5", "Gestión de identidades"),
            ("A.5.17", "A.5", "Información de autenticación"),
            ("A.5.18", "A.5", "Derechos de acceso"),
            ("A.5.23", "A.5", "Seguridad en servicios en la nube"),
            ("A.5.24", "A.5", "Planificación de gestión de incidentes"),
            ("A.5.29", "A.5", "Seguridad durante la interrupción"),
            ("A.5.30", "A.5", "Preparación TIC para continuidad de negocio"),
            # A.6 Personas (15)
            ("A.6.1", "A.6", "Selección de personal"),
            ("A.6.2", "A.6", "Términos y condiciones de empleo"),
            ("A.6.3", "A.6", "Concienciación, educación y formación"),
            ("A.6.4", "A.6", "Proceso disciplinario"),
            ("A.6.5", "A.6", "Responsabilidades tras cese de empleo"),
            ("A.6.6", "A.6", "Acuerdos de confidencialidad"),
            ("A.6.7", "A.6", "Trabajo remoto seguro"),
            ("A.6.8", "A.6", "Notificación de eventos de seguridad"),
            ("A.6.1", "A.6", "Verificación periódica de antecedentes"),
            ("A.6.3", "A.6", "Simulacros trimestrales de phishing"),
            ("A.6.3", "A.6", "Capacitación ISO 27001 para custodios"),
            ("A.6.5", "A.6", "Revocación inmediata de accesos por cese"),
            ("A.6.6", "A.6", "Acuerdos NDA con proveedores externos"),
            ("A.6.7", "A.6", "Endurecimiento de equipos en teletrabajo"),
            ("A.6.8", "A.6", "Canal interno de reporte de incidentes"),
            # A.7 Físicos (15)
            ("A.7.1", "A.7", "Perímetros de seguridad física"),
            ("A.7.2", "A.7", "Controles físicos de entrada"),
            ("A.7.3", "A.7", "Seguridad de oficinas y salas"),
            ("A.7.4", "A.7", "Monitoreo de seguridad física"),
            ("A.7.5", "A.7", "Protección contra amenazas físicas y ambientales"),
            ("A.7.6", "A.7", "Trabajo en áreas seguras"),
            ("A.7.7", "A.7", "Escritorio y pantalla limpios"),
            ("A.7.8", "A.7", "Ubicación y protección de equipos"),
            ("A.7.9", "A.7", "Seguridad de activos fuera de las instalaciones"),
            ("A.7.10", "A.7", "Medios de almacenamiento"),
            ("A.7.11", "A.7", "Servicios de suministro eléctrico y UPS"),
            ("A.7.12", "A.7", "Seguridad del cableado"),
            ("A.7.13", "A.7", "Mantenimiento de equipos"),
            ("A.7.14", "A.7", "Eliminación segura o reutilización de equipos"),
            ("A.7.2", "A.7", "Bitácora de acceso físico al centro de datos"),
            # A.8 Tecnológicos (15)
            ("A.8.1", "A.8", "Dispositivos de usuario final"),
            ("A.8.2", "A.8", "Derechos de acceso privilegiado"),
            ("A.8.3", "A.8", "Restricción del acceso a la información"),
            ("A.8.5", "A.8", "Autenticación segura"),
            ("A.8.7", "A.8", "Protección contra malware"),
            ("A.8.8", "A.8", "Gestión de vulnerabilidades técnicas"),
            ("A.8.9", "A.8", "Gestión de la configuración"),
            ("A.8.12", "A.8", "Prevención de fuga de datos"),
            ("A.8.13", "A.8", "Copias de seguridad de la información"),
            ("A.8.15", "A.8", "Registro de eventos (Logging)"),
            ("A.8.16", "A.8", "Actividades de monitoreo"),
            ("A.8.20", "A.8", "Seguridad de redes"),
            ("A.8.22", "A.8", "Segregación de redes"),
            ("A.8.24", "A.8", "Uso de criptografía"),
            ("A.8.25", "A.8", "Ciclo de vida de desarrollo seguro"),
        ]
        estados_ciclo = [
            Control.ESTADO_VERIFICADO,
            Control.ESTADO_IMPLEMENTADO,
            Control.ESTADO_EN_IMPLEMENTACION,
            Control.ESTADO_PROPUESTO,
        ]
        controles = {}
        for idx, (cod_anexo, dominio, nombre) in enumerate(anexo_catalogo, start=1):
            cod_sim = f"SIM-CTL-{idx:03d}"
            # Asegurar que A.5.15 (idx 8) y A.8.5 (idx 49) estén IMPLEMENTADO/VERIFICADO y al día
            if cod_anexo in ("A.5.15", "A.8.5"):
                estado = Control.ESTADO_VERIFICADO
                fecha_rev = hoy - timedelta(days=20)
                periodicidad = 90
            else:
                estado = estados_ciclo[idx % len(estados_ciclo)]
                periodicidad = 90 if idx % 3 != 0 else 60
                # Cada 5to control tendrá revisión vencida para alimentar IND05
                if idx % 5 == 0:
                    fecha_rev = hoy - timedelta(days=periodicidad + 25)
                else:
                    fecha_rev = hoy - timedelta(days=15 + (idx % 30))

            ctl, _ = Control.objects.update_or_create(
                codigo_sim=cod_sim,
                defaults={
                    "codigo_anexo_a": cod_anexo,
                    "nombre": nombre,
                    "dominio": dominio,
                    "descripcion": f"Control ISO/IEC 27001:2022 {cod_anexo} - {nombre}.",
                    "estado": estado,
                    "responsable": responsable,
                    "fecha_ultima_revision": fecha_rev,
                    "periodicidad_dias": periodicidad,
                },
            )
            controles[cod_sim] = ctl
        return controles

    def _seed_escenarios(
        self,
        activos: dict[str, Activo],
        amenazas: list[Amenaza],
        vulnerabilidades: list[Vulnerabilidad],
        controles: dict[str, Control],
        usuarios: dict[str, Usuario],
        hoy,
    ) -> dict[str, EscenarioRiesgo]:
        oficial = usuarios[Rol.OFICIAL_SEGURIDAD]
        gerencia = usuarios[Rol.GERENCIA_GENERAL]
        custodio = usuarios[Rol.JEFE_TI_CUSTODIO]

        # Controles clave por código Anexo A
        ctl_a515 = next(c for c in controles.values() if c.codigo_anexo_a == "A.5.15")
        ctl_a85 = next(c for c in controles.values() if c.codigo_anexo_a == "A.8.5")
        lista_controles = list(controles.values())
        lista_activos = list(activos.values())
        trimestres = ["2026-Q1", "2026-Q2", "2026-Q3", "2026-Q4"]

        escenarios = {}

        # Definiciones explícitas para casos clave del SPEC
        especiales = {
            1: {
                "activo": activos["SIM-ACT-001"],  # BD Core Financiero (C=5,I=5,A=4 -> V=5)
                "nombre": "Acceso no autorizado a BD Core Financiero (Caso SIM-001)",
                "amz_idx": 0,
                "vul_idx": 0,
                "estado": EscenarioRiesgo.ESTADO_ACTIVO,
                "trimestre": "2026-Q1",
                "p_inh": 4,
                "i_inh": 5,  # R_inh = 20 (Crítico)
                "p_res": 2,
                "i_res": 5,  # R_res = 10 (Alto), RR = 50.0%
                "dias_eval": 15,
                "controles": [ctl_a515, ctl_a85],
                "tratamiento": (TratamientoRiesgo.TIPO_MITIGAR, TratamientoRiesgo.ESTADO_APROBADO, True),
            },
            14: {
                "activo": activos["SIM-ACT-007"],  # API Banca Móvil (V=5)
                "nombre": "Explotación de API Banca Móvil sin validación de entradas",
                "amz_idx": 1,
                "vul_idx": 4,
                "estado": EscenarioRiesgo.ESTADO_ACTIVO,
                "trimestre": "2026-Q2",
                "p_inh": 4,
                "i_inh": 5,  # R_inh = 20
                "p_res": 3,
                "i_res": 4,  # R_res = 12 (Empate ROA #1: V=5, C3=2, C4=1, C5=45d)
                "dias_eval": 45,
                "controles": [ctl_a85, lista_controles[47]],
                "tratamiento": (TratamientoRiesgo.TIPO_MITIGAR, TratamientoRiesgo.ESTADO_EN_EJECUCION, False),
            },
            10: {
                "activo": activos["SIM-ACT-013"],  # Servidor de Correo (V=5)
                "nombre": "Compromiso de Servidor de Correo mediante phishing dirigido",
                "amz_idx": 3,
                "vul_idx": 9,
                "estado": EscenarioRiesgo.ESTADO_ACTIVO,
                "trimestre": "2026-Q2",
                "p_inh": 4,
                "i_inh": 4,  # R_inh = 16
                "p_res": 3,
                "i_res": 4,  # R_res = 12 (Empate ROA #2: V=5, C3=1, C4=0, C5=60d)
                "dias_eval": 60,
                "controles": [ctl_a515, lista_controles[17]],
                "tratamiento": (TratamientoRiesgo.TIPO_MITIGAR, TratamientoRiesgo.ESTADO_APROBADO, True),
            },
            19: {
                "activo": activos["SIM-ACT-025"],  # Equipos de Imprenta (V=3)
                "nombre": "Indisponibilidad prolongada en Equipos de Imprenta",
                "amz_idx": 6,
                "vul_idx": 11,
                "estado": EscenarioRiesgo.ESTADO_ACTIVO,
                "trimestre": "2026-Q1",
                "p_inh": 3,
                "i_inh": 4,  # R_inh = 12, sin residual -> R_vig = 12 (Empate ROA #3: V=3, C3=0, C4=0, C5=90d)
                "p_res": None,
                "i_res": None,
                "dias_eval": 90,
                "controles": [],
                "tratamiento": (TratamientoRiesgo.TIPO_ACEPTAR, TratamientoRiesgo.ESTADO_PENDIENTE, False),
            },
        }

        triadas_usadas = set()
        for cfg in especiales.values():
            triadas_usadas.add(
                (cfg["activo"].id, amenazas[cfg["amz_idx"]].id, vulnerabilidades[cfg["vul_idx"]].id)
            )

        for num in range(1, 46):
            cod_sim = f"SIM-ESC-{num:03d}"
            if num in especiales:
                cfg = especiales[num]
                activo = cfg["activo"]
                amz = amenazas[cfg["amz_idx"]]
                vul = vulnerabilidades[cfg["vul_idx"]]
                nombre = cfg["nombre"]
                estado = cfg["estado"]
                trimestre = cfg["trimestre"]
                p_inh, i_inh = cfg["p_inh"], cfg["i_inh"]
                p_res, i_res = cfg["p_res"], cfg["i_res"]
                dias_eval = cfg["dias_eval"]
                ctls_esc = cfg["controles"]
                trat_cfg = cfg["tratamiento"]
            else:
                # Selección determinista garantizando tríada única
                act_idx = (num - 1) % len(lista_activos)
                amz_idx = (num * 3) % len(amenazas)
                vul_idx = (num * 5) % len(vulnerabilidades)
                while (
                    lista_activos[act_idx].id,
                    amenazas[amz_idx].id,
                    vulnerabilidades[vul_idx].id,
                ) in triadas_usadas:
                    vul_idx = (vul_idx + 1) % len(vulnerabilidades)
                    if vul_idx == (num * 5) % len(vulnerabilidades):
                        amz_idx = (amz_idx + 1) % len(amenazas)
                activo = lista_activos[act_idx]
                amz = amenazas[amz_idx]
                vul = vulnerabilidades[vul_idx]
                triadas_usadas.add((activo.id, amz.id, vul.id))

                nombre = f"{amz.nombre} en {activo.nombre}"
                # 3 escenarios en borrador (43, 44, 45) para validar exclusión en MIS/vistas
                estado = (
                    EscenarioRiesgo.ESTADO_EN_ELABORACION
                    if num >= 43
                    else EscenarioRiesgo.ESTADO_ACTIVO
                )
                trimestre = trimestres[(num - 1) % len(trimestres)]

                # Distribución variada evitando empatar con R_vig=12 (salvo 14, 10, 19)
                perfiles = [
                    (5, 4, 4, 4),  # inh=20 -> res=16
                    (5, 5, 4, 5),  # inh=25 -> res=20
                    (4, 4, 2, 4),  # inh=16 -> res=8
                    (3, 5, 2, 5),  # inh=15 -> res=10
                    (3, 3, 2, 3),  # inh=9  -> res=6
                    (2, 4, 1, 4),  # inh=8  -> res=4
                    (2, 2, 1, 2),  # inh=4  -> res=2
                    (4, 4, None, None),  # inh=16 sin residual
                    (3, 3, None, None),  # inh=9 sin residual
                ]
                p_inh, i_inh, p_res, i_res = perfiles[num % len(perfiles)]
                dias_eval = 10 + (num * 4) % 85
                ctls_esc = (
                    [lista_controles[num % len(lista_controles)], lista_controles[(num + 7) % len(lista_controles)]]
                    if p_res is not None
                    else []
                )
                if num % 6 == 0:
                    trat_cfg = (TratamientoRiesgo.TIPO_ACEPTAR, TratamientoRiesgo.ESTADO_PENDIENTE, False)
                elif num % 3 == 0:
                    trat_cfg = (TratamientoRiesgo.TIPO_MITIGAR, TratamientoRiesgo.ESTADO_APROBADO, True)
                else:
                    trat_cfg = (TratamientoRiesgo.TIPO_MITIGAR, TratamientoRiesgo.ESTADO_EN_EJECUCION, False)

            esc, _ = EscenarioRiesgo.objects.update_or_create(
                codigo_sim=cod_sim,
                defaults={
                    "nombre": nombre,
                    "descripcion": f"Escenario simulado {cod_sim} sobre {activo.codigo_sim}.",
                    "activo": activo,
                    "amenaza": amz,
                    "vulnerabilidad": vul,
                    "estado": estado,
                    "trimestre": trimestre,
                    "creado_por": oficial,
                },
            )
            escenarios[cod_sim] = esc

            # Vincular controles
            for ctl in ctls_esc:
                EscenarioControl.objects.get_or_create(escenario=esc, control=ctl)

            # Evaluación inherente vigente (escenario 42 sin evaluación para alimentar IND03)
            if num != 42:
                fecha_inh = (
                    hoy - timedelta(days=dias_eval + 15)
                    if p_res is not None
                    else hoy - timedelta(days=dias_eval)
                )
                EvaluacionRiesgo.objects.update_or_create(
                    escenario=esc,
                    tipo_evaluacion=EvaluacionRiesgo.TIPO_INHERENTE,
                    vigente=True,
                    defaults={
                        "probabilidad": p_inh,
                        "impacto": i_inh,
                        "justificacion": f"Evaluación inherente determinista para {cod_sim}.",
                        "fecha_evaluacion": fecha_inh,
                        "evaluador": oficial,
                    },
                )

                if p_res is not None and i_res is not None:
                    EvaluacionRiesgo.objects.update_or_create(
                        escenario=esc,
                        tipo_evaluacion=EvaluacionRiesgo.TIPO_RESIDUAL,
                        vigente=True,
                        defaults={
                            "probabilidad": p_res,
                            "impacto": i_res,
                            "justificacion": f"Reevaluación residual tras aplicación de controles en {cod_sim}.",
                            "fecha_evaluacion": hoy - timedelta(days=dias_eval),
                            "evaluador": oficial,
                        },
                    )

            # Plan de tratamiento
            tipo_t, est_t, aprob_t = trat_cfg
            if not TratamientoRiesgo.objects.filter(escenario=esc).exists():
                TratamientoRiesgo.objects.create(
                    escenario=esc,
                    tipo_tratamiento=tipo_t,
                    descripcion=f"Plan de tratamiento ({tipo_t}) para {cod_sim}.",
                    responsable=custodio,
                    fecha_objetivo=hoy + timedelta(days=30),
                    aprobado_gerencia=aprob_t,
                    aprobado_por=gerencia if aprob_t else None,
                    fecha_aprobacion=timezone.now() if aprob_t else None,
                    estado=est_t,
                )

        return escenarios

    def _seed_auditorias(self, usuarios: dict[str, Usuario], hoy) -> list[Auditoria]:
        auditor = usuarios[Rol.AUDITOR_INTERNO]
        datos = [
            ("SIM-AUD-001", "Auditoría Interna ISO 27001 - Q1 2026", "Core financiero y bases de datos", "2026-Q1", Auditoria.ESTADO_CERRADA, 180, 150),
            ("SIM-AUD-002", "Auditoría Interna ISO 27001 - Q2 2026", "Canales digitales y correo institucional", "2026-Q2", Auditoria.ESTADO_EN_CURSO, 95, None),
            ("SIM-AUD-003", "Auditoría Interna ISO 27001 - Q3 2026", "Redes, perimetral y continuidad TIC", "2026-Q3", Auditoria.ESTADO_EN_CURSO, 45, None),
            ("SIM-AUD-004", "Auditoría Interna ISO 27001 - Q4 2026", "Controles físicos, personas y cumplimiento", "2026-Q4", Auditoria.ESTADO_PLANIFICADA, 10, None),
        ]
        auditorias = []
        for cod, titulo, alcance, periodo, estado, d_ini, d_fin in datos:
            aud, _ = Auditoria.objects.update_or_create(
                codigo_sim=cod,
                defaults={
                    "titulo": titulo,
                    "alcance": alcance,
                    "periodo": periodo,
                    "criterios": "ISO/IEC 27001:2022 - Anexo A",
                    "estado": estado,
                    "fecha_inicio": hoy - timedelta(days=d_ini),
                    "fecha_fin": (hoy - timedelta(days=d_fin)) if d_fin is not None else None,
                    "id_auditor": auditor,
                },
            )
            auditorias.append(aud)
        return auditorias

    def _seed_hallazgos(
        self,
        auditorias: list[Auditoria],
        controles: dict[str, Control],
        escenarios: dict[str, EscenarioRiesgo],
        usuarios: dict[str, Usuario],
        hoy,
    ) -> dict[str, Hallazgo]:
        auditor = usuarios[Rol.AUDITOR_INTERNO]
        lista_ctls = list(controles.values())
        # Excluir SIM-ESC-010, SIM-ESC-014, SIM-ESC-019 y borradores del pool genérico
        escenarios_pool = [
            e
            for cod, e in sorted(escenarios.items())
            if cod not in ("SIM-ESC-010", "SIM-ESC-014", "SIM-ESC-019")
            and e.estado == EscenarioRiesgo.ESTADO_ACTIVO
        ]

        hallazgos = {}
        # 25 hallazgos (SIM-HAL-001 a SIM-HAL-025)
        for num in range(1, 26):
            cod_sim = f"SIM-HAL-{num:03d}"
            if num == 1:
                # Hallazgo clave para SIM-ESC-014: NC Mayor abierta (C3=2)
                esc = escenarios["SIM-ESC-014"]
                aud = auditorias[1]
                ctl = lista_ctls[48]  # A.8.5
                sev = Hallazgo.SEV_MAYOR
                est = Hallazgo.ESTADO_ABIERTO
                titulo = "Falta de validación estricta y MFA en API Banca Móvil"
                f_det = hoy - timedelta(days=40)
                f_cierre = None
            elif num == 2:
                # Hallazgo clave para SIM-ESC-010: NC Menor abierta (C3=1)
                esc = escenarios["SIM-ESC-010"]
                aud = auditorias[1]
                ctl = lista_ctls[17]  # A.6.3
                sev = Hallazgo.SEV_MENOR
                est = Hallazgo.ESTADO_ABIERTO
                titulo = "Reglas antiphishing incompletas en Servidor de Correo"
                f_det = hoy - timedelta(days=35)
                f_cierre = None
            else:
                esc = escenarios_pool[(num - 3) % len(escenarios_pool)]
                aud = auditorias[(num - 1) % len(auditorias)]
                ctl = lista_ctls[(num * 2) % len(lista_ctls)]
                sev = [Hallazgo.SEV_MAYOR, Hallazgo.SEV_MENOR, Hallazgo.SEV_OBSERVACION][num % 3]
                if num <= 10:
                    est = Hallazgo.ESTADO_CERRADO
                    f_det = hoy - timedelta(days=75 + num)
                    f_cierre = f_det + timedelta(days=18 + (num % 10))
                elif num <= 18:
                    est = Hallazgo.ESTADO_EN_TRATAMIENTO
                    f_det = hoy - timedelta(days=30 + num)
                    f_cierre = None
                else:
                    est = Hallazgo.ESTADO_ABIERTO
                    f_det = hoy - timedelta(days=15 + (num % 15))
                    f_cierre = None
                titulo = f"Hallazgo de auditoría {cod_sim} sobre {ctl.codigo_anexo_a}"

            hal, _ = Hallazgo.objects.update_or_create(
                codigo_sim=cod_sim,
                defaults={
                    "titulo": titulo,
                    "descripcion": f"Descripción técnica sintética del hallazgo {cod_sim}.",
                    "severidad": sev,
                    "estado_hal": est,
                    "auditoria": aud,
                    "control": ctl,
                    "escenario": esc,
                    "id_auditor": auditor,
                    "fecha_deteccion": f_det,
                    "fecha_cierre": f_cierre,
                },
            )
            hallazgos[cod_sim] = hal
        return hallazgos

    def _seed_acciones(
        self,
        hallazgos: dict[str, Hallazgo],
        usuarios: dict[str, Usuario],
        hoy,
    ) -> dict[str, AccionCorrectiva]:
        responsable = usuarios[Rol.JEFE_TI_CUSTODIO]
        verificador = usuarios[Rol.AUDITOR_INTERNO]

        acciones = {}
        # 40 acciones correctivas (SIM-ACC-001 a SIM-ACC-040)
        # SIM-ACC-001 -> SIM-HAL-001 (SIM-ESC-014): abierta y VENCIDA (C4=1)
        # SIM-ACC-002 -> SIM-HAL-002 (SIM-ESC-010): abierta y NO vencida (C4=0)
        hal_genericos = [
            h for cod, h in sorted(hallazgos.items()) if cod not in ("SIM-HAL-001", "SIM-HAL-002")
        ]

        for num in range(1, 41):
            cod_sim = f"SIM-ACC-{num:03d}"
            if num == 1:
                hal = hallazgos["SIM-HAL-001"]
                estado = AccionCorrectiva.ESTADO_EN_PROGRESO
                f_comp = hoy - timedelta(days=12)  # Vencida -> C4=1 en SIM-ESC-014
                f_cierre = None
                evid = ""
                verif = None
            elif num == 2:
                hal = hallazgos["SIM-HAL-002"]
                estado = AccionCorrectiva.ESTADO_EN_PROGRESO
                f_comp = hoy + timedelta(days=20)  # Aún vigente -> C4=0 en SIM-ESC-010
                f_cierre = None
                evid = ""
                verif = None
            else:
                hal = hal_genericos[(num - 3) % len(hal_genericos)]
                if hal.estado_hal == Hallazgo.ESTADO_CERRADO:
                    estado = AccionCorrectiva.ESTADO_CERRADA_VERIFICADA
                    f_comp = hal.fecha_deteccion + timedelta(days=25)
                    f_cierre = hal.fecha_cierre or (hal.fecha_deteccion + timedelta(days=20))
                    evid = f"evidencias/sim/{cod_sim}_evidencia.pdf"
                    verif = verificador
                elif num % 5 == 0:
                    estado = AccionCorrectiva.ESTADO_PENDIENTE_VERIFICACION
                    f_comp = hoy + timedelta(days=10)
                    f_cierre = None
                    evid = f"evidencias/sim/{cod_sim}_borrador.pdf"
                    verif = None
                elif num % 7 == 0:
                    estado = AccionCorrectiva.ESTADO_RECHAZADA
                    f_comp = hoy - timedelta(days=5)
                    f_cierre = None
                    evid = f"evidencias/sim/{cod_sim}_rechazada.pdf"
                    verif = verificador
                elif num % 3 == 0:
                    estado = AccionCorrectiva.ESTADO_ABIERTA
                    f_comp = hoy - timedelta(days=8)  # Vencida
                    f_cierre = None
                    evid = ""
                    verif = None
                else:
                    estado = AccionCorrectiva.ESTADO_EN_PROGRESO
                    f_comp = hoy + timedelta(days=15 + (num % 20))
                    f_cierre = None
                    evid = ""
                    verif = None

            acc, _ = AccionCorrectiva.objects.update_or_create(
                codigo_sim=cod_sim,
                defaults={
                    "descripcion": f"Acción correctiva {cod_sim} para atender {hal.codigo_sim}.",
                    "id_hallazgo": hal,
                    "id_responsable": responsable,
                    "id_verificador": verif,
                    "fecha_compromiso": f_comp,
                    "fecha_cierre": f_cierre,
                    "evidencia": evid,
                    "estado_acc": estado,
                    "comentario_verificacion": (
                        "Cierre verificado conforme ISO/IEC 27001:2022."
                        if estado == AccionCorrectiva.ESTADO_CERRADA_VERIFICADA
                        else ""
                    ),
                },
            )
            acciones[cod_sim] = acc
        return acciones

    def _seed_bitacora_inicial(self, usuarios: dict[str, Usuario]):
        if BitacoraOperacion.objects.filter(operacion="SEED_INICIAL").exists():
            return
        registrar_bitacora(
            usuario=usuarios[Rol.ADMINISTRADOR_SISTEMA].username,
            rol=Rol.ADMINISTRADOR_SISTEMA,
            ip="127.0.0.1",
            entidad="Sistema",
            pk_entidad="SIGRA-ISO",
            operacion="SEED_INICIAL",
            resultado="EXITO",
            payload_nuevo={"mensaje": "Carga inicial determinista SIM- completada."},
        )
        registrar_bitacora(
            usuario=usuarios[Rol.GERENCIA_GENERAL].username,
            rol=Rol.GERENCIA_GENERAL,
            ip="127.0.0.1",
            entidad="TratamientoRiesgo",
            pk_entidad="SIM-ESC-001",
            operacion="APROBAR_TRATAMIENTO",
            resultado="EXITO",
            payload_nuevo={"escenario": "SIM-ESC-001", "estado": "APROBADO"},
        )
        registrar_bitacora(
            usuario=usuarios[Rol.AUDITOR_INTERNO].username,
            rol=Rol.AUDITOR_INTERNO,
            ip="127.0.0.1",
            entidad="AccionCorrectiva",
            pk_entidad="SIM-ACC-003",
            operacion="CIERRE_VERIFICADO",
            resultado="EXITO",
            payload_nuevo={"accion": "SIM-ACC-003", "estado": "CERRADA_VERIFICADA"},
        )
        registrar_bloqueo_403(
            usuario=usuarios[Rol.JEFE_TI_CUSTODIO].username,
            rol=Rol.JEFE_TI_CUSTODIO,
            ip="127.0.0.1",
            entidad="AccionCorrectiva",
            pk_entidad="SIM-ACC-001",
            operacion="CIERRE_VERIFICADO",
            motivo="Intento simulado de autocierre bloqueado por SoD (RN09).",
        )
