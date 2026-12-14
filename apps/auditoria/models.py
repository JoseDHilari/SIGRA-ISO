from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CheckConstraint, F, Q
from django.utils import timezone


class Auditoria(models.Model):
    ESTADO_PLANIFICADA = "PLANIFICADA"
    ESTADO_EN_CURSO = "EN_CURSO"
    ESTADO_CERRADA = "CERRADA"
    ESTADOS_CHOICES = [
        (ESTADO_PLANIFICADA, "Planificada"),
        (ESTADO_EN_CURSO, "En curso"),
        (ESTADO_CERRADA, "Cerrada"),
    ]

    codigo_sim = models.CharField(max_length=30, unique=True, verbose_name="Código SIM")
    titulo = models.CharField(max_length=200, verbose_name="Título")
    alcance = models.TextField(verbose_name="Alcance")
    periodo = models.CharField(max_length=20, verbose_name="Periodo / Trimestre")
    criterios = models.CharField(
        max_length=250,
        default="ISO/IEC 27001:2022",
        verbose_name="Criterios de auditoría",
    )
    estado = models.CharField(
        max_length=20,
        choices=ESTADOS_CHOICES,
        default=ESTADO_PLANIFICADA,
        verbose_name="Estado",
    )
    fecha_inicio = models.DateField(default=timezone.localdate, verbose_name="Fecha de inicio")
    fecha_fin = models.DateField(null=True, blank=True, verbose_name="Fecha de fin")
    id_auditor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="auditorias_lideradas",
        db_column="id_auditor",
        verbose_name="Auditor Interno",
    )

    class Meta:
        db_table = "auditoria_auditoria"
        verbose_name = "Auditoría Interna"
        verbose_name_plural = "Auditorías Internas"
        ordering = ["codigo_sim"]

    def __str__(self) -> str:
        return f"{self.codigo_sim} ({self.periodo}) - {self.titulo}"


class Hallazgo(models.Model):
    SEV_MAYOR = "MAYOR"
    SEV_MENOR = "MENOR"
    SEV_OBSERVACION = "OBSERVACION"
    SEVERIDADES_CHOICES = [
        (SEV_MAYOR, "No Conformidad Mayor"),
        (SEV_MENOR, "No Conformidad Menor"),
        (SEV_OBSERVACION, "Observación"),
    ]

    ESTADO_ABIERTO = "ABIERTO"
    ESTADO_EN_TRATAMIENTO = "EN_TRATAMIENTO"
    ESTADO_CERRADO = "CERRADO"
    ESTADOS_CHOICES = [
        (ESTADO_ABIERTO, "Abierto"),
        (ESTADO_EN_TRATAMIENTO, "En tratamiento"),
        (ESTADO_CERRADO, "Cerrado"),
    ]

    codigo_sim = models.CharField(max_length=30, unique=True, verbose_name="Código SIM")
    titulo = models.CharField(max_length=250, verbose_name="Título del hallazgo")
    descripcion = models.TextField(verbose_name="Descripción")
    severidad = models.CharField(
        max_length=15,
        choices=SEVERIDADES_CHOICES,
        verbose_name="Severidad",
    )
    estado_hal = models.CharField(
        max_length=20,
        choices=ESTADOS_CHOICES,
        default=ESTADO_ABIERTO,
        verbose_name="Estado del hallazgo",
    )
    auditoria = models.ForeignKey(
        Auditoria,
        on_delete=models.PROTECT,
        related_name="hallazgos",
        verbose_name="Auditoría",
    )
    control = models.ForeignKey(
        "riesgos.Control",
        on_delete=models.PROTECT,
        related_name="hallazgos",
        null=True,
        blank=True,
        verbose_name="Control Anexo A",
    )
    escenario = models.ForeignKey(
        "riesgos.EscenarioRiesgo",
        on_delete=models.PROTECT,
        related_name="hallazgos",
        null=True,
        blank=True,
        verbose_name="Escenario de riesgo",
    )
    id_auditor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hallazgos_registrados",
        db_column="id_auditor",
        verbose_name="Auditor que registra",
    )
    fecha_deteccion = models.DateField(
        default=timezone.localdate,
        verbose_name="Fecha de detección",
    )
    fecha_cierre = models.DateField(null=True, blank=True, verbose_name="Fecha de cierre")

    class Meta:
        db_table = "auditoria_hallazgo"
        verbose_name = "Hallazgo de Auditoría"
        verbose_name_plural = "Hallazgos de Auditoría"
        ordering = ["codigo_sim"]

    def __str__(self) -> str:
        return f"{self.codigo_sim} [{self.severidad}] - {self.titulo}"


class AccionCorrectiva(models.Model):
    ESTADO_ABIERTA = "ABIERTA"
    ESTADO_EN_PROGRESO = "EN_PROGRESO"
    ESTADO_PENDIENTE_VERIFICACION = "PENDIENTE_VERIFICACION"
    ESTADO_CERRADA_VERIFICADA = "CERRADA_VERIFICADA"
    ESTADO_RECHAZADA = "RECHAZADA"
    ESTADOS_CHOICES = [
        (ESTADO_ABIERTA, "Abierta"),
        (ESTADO_EN_PROGRESO, "En progreso"),
        (ESTADO_PENDIENTE_VERIFICACION, "Pendiente de verificación"),
        (ESTADO_CERRADA_VERIFICADA, "Cerrada verificada"),
        (ESTADO_RECHAZADA, "Rechazada"),
    ]

    codigo_sim = models.CharField(max_length=30, unique=True, verbose_name="Código SIM")
    descripcion = models.TextField(verbose_name="Descripción de la acción")
    id_hallazgo = models.ForeignKey(
        Hallazgo,
        on_delete=models.CASCADE,
        related_name="acciones",
        db_column="id_hallazgo",
        verbose_name="Hallazgo",
    )
    id_responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="acciones_responsable",
        db_column="id_responsable",
        verbose_name="Responsable de ejecución",
    )
    id_verificador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="acciones_verificadas",
        db_column="id_verificador",
        null=True,
        blank=True,
        verbose_name="Verificador (Auditor Interno)",
    )
    fecha_compromiso = models.DateField(verbose_name="Fecha de compromiso")
    fecha_cierre = models.DateField(null=True, blank=True, verbose_name="Fecha de cierre")
    evidencia = models.FileField(
        upload_to="evidencias/%Y/%m/",
        blank=True,
        default="",
        verbose_name="Evidencia documental",
    )
    estado_acc = models.CharField(
        max_length=30,
        choices=ESTADOS_CHOICES,
        default=ESTADO_ABIERTA,
        verbose_name="Estado de la acción",
    )
    comentario_verificacion = models.TextField(
        blank=True,
        default="",
        verbose_name="Comentario de verificación",
    )

    class Meta:
        db_table = "auditoria_accioncorrectiva"
        verbose_name = "Acción Correctiva"
        verbose_name_plural = "Acciones Correctivas"
        ordering = ["codigo_sim"]
        constraints = [
            CheckConstraint(
                condition=Q(id_verificador__isnull=True)
                | ~Q(id_verificador=F("id_responsable")),
                name="chk_accion_sod_verificador_distinto_responsable",
            ),
        ]

    def clean(self):
        super().clean()
        if self.id_verificador_id and self.id_responsable_id:
            if self.id_verificador_id == self.id_responsable_id:
                raise ValidationError(
                    "Violación SoD (RN09): el verificador no puede ser el mismo responsable de la acción."
                )
        if self.estado_acc == self.ESTADO_CERRADA_VERIFICADA:
            if not self.evidencia or not str(self.evidencia).strip():
                raise ValidationError(
                    "Violación RN09: el cierre verificado exige evidencia adjunta no vacía."
                )
            if not self.id_verificador_id:
                raise ValidationError(
                    "Violación RN09: el cierre verificado exige un verificador con rol Auditor Interno."
                )

    def __str__(self) -> str:
        return f"{self.codigo_sim} ({self.estado_acc}) -> {self.id_hallazgo.codigo_sim}"
