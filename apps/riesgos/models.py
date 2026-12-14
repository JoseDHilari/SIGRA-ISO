from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.utils import timezone


def clasificar_zona_riesgo(puntaje: int) -> str:
    """RN03-RN04: Bajo (1-4), Medio (5-9), Alto (10-16), Crítico (17-25)."""
    if puntaje <= 4:
        return "Bajo"
    if puntaje <= 9:
        return "Medio"
    if puntaje <= 16:
        return "Alto"
    return "Crítico"


# Catálogo oficial cerrado de los 93 controles del Anexo A de ISO/IEC 27001:2022:
# A.5 (37 controles: A.5.1..A.5.37), A.6 (8: A.6.1..A.6.8),
# A.7 (14: A.7.1..A.7.14), A.8 (34: A.8.1..A.8.34).
CODIGOS_ANEXO_A_93: frozenset[str] = frozenset(
    [f"A.5.{i}" for i in range(1, 38)]
    + [f"A.6.{i}" for i in range(1, 9)]
    + [f"A.7.{i}" for i in range(1, 15)]
    + [f"A.8.{i}" for i in range(1, 35)]
)


def validar_codigo_anexo_a_oficial(codigo: str, dominio: str | None = None) -> None:
    codigo_norm = (codigo or "").strip()
    if codigo_norm not in CODIGOS_ANEXO_A_93:
        raise ValidationError(
            f"El código '{codigo_norm}' no pertenece al catálogo oficial de los 93 controles "
            "del Anexo A de ISO/IEC 27001:2022 (A.5.1–A.5.37, A.6.1–A.6.8, A.7.1–A.7.14, A.8.1–A.8.34)."
        )
    if dominio and not codigo_norm.startswith(f"{dominio}."):
        raise ValidationError(
            f"El código '{codigo_norm}' no corresponde al dominio seleccionado ({dominio})."
        )


class Amenaza(models.Model):
    codigo = models.CharField(max_length=30, unique=True, verbose_name="Código")
    nombre = models.CharField(max_length=200, verbose_name="Nombre")
    tipo = models.CharField(max_length=100, blank=True, default="", verbose_name="Tipo")
    fuente_referencia = models.CharField(
        max_length=120,
        default="MAGERIT v3.0 / NIST SP 800-30",
        verbose_name="Fuente de referencia",
    )
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")

    class Meta:
        db_table = "riesgos_amenaza"
        verbose_name = "Amenaza"
        verbose_name_plural = "Amenazas"
        ordering = ["codigo"]

    def __str__(self) -> str:
        return f"{self.codigo} - {self.nombre}"


class Vulnerabilidad(models.Model):
    codigo = models.CharField(max_length=30, unique=True, verbose_name="Código")
    nombre = models.CharField(max_length=200, verbose_name="Nombre")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")

    class Meta:
        db_table = "riesgos_vulnerabilidad"
        verbose_name = "Vulnerabilidad"
        verbose_name_plural = "Vulnerabilidades"
        ordering = ["codigo"]

    def __str__(self) -> str:
        return f"{self.codigo} - {self.nombre}"


class Control(models.Model):
    DOMINIO_A5 = "A.5"
    DOMINIO_A6 = "A.6"
    DOMINIO_A7 = "A.7"
    DOMINIO_A8 = "A.8"
    DOMINIOS_CHOICES = [
        (DOMINIO_A5, "A.5 Controles Organizacionales"),
        (DOMINIO_A6, "A.6 Controles de Personas"),
        (DOMINIO_A7, "A.7 Controles Físicos"),
        (DOMINIO_A8, "A.8 Controles Tecnológicos"),
    ]

    ESTADO_PROPUESTO = "PROPUESTO"
    ESTADO_EN_IMPLEMENTACION = "EN_IMPLEMENTACION"
    ESTADO_IMPLEMENTADO = "IMPLEMENTADO"
    ESTADO_VERIFICADO = "VERIFICADO"
    ESTADOS_CHOICES = [
        (ESTADO_PROPUESTO, "Propuesto"),
        (ESTADO_EN_IMPLEMENTACION, "En implementación"),
        (ESTADO_IMPLEMENTADO, "Implementado"),
        (ESTADO_VERIFICADO, "Verificado"),
    ]

    codigo_sim = models.CharField(max_length=30, unique=True, verbose_name="Código SIM")
    codigo_anexo_a = models.CharField(
        max_length=15,
        validators=[
            RegexValidator(
                regex=r"^A\.[5-8]\.\d{1,2}$",
                message="El código del Anexo A debe tener el formato A.x.y (dominios A.5 a A.8).",
            )
        ],
        verbose_name="Código Anexo A",
    )
    nombre = models.CharField(max_length=250, verbose_name="Nombre del control")
    dominio = models.CharField(max_length=5, choices=DOMINIOS_CHOICES, verbose_name="Dominio")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")
    estado = models.CharField(
        max_length=25,
        choices=ESTADOS_CHOICES,
        default=ESTADO_PROPUESTO,
        verbose_name="Estado",
    )
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="controles_responsable",
        null=True,
        blank=True,
        verbose_name="Responsable",
    )
    fecha_ultima_revision = models.DateField(
        null=True,
        blank=True,
        verbose_name="Fecha de última revisión",
    )
    periodicidad_dias = models.PositiveIntegerField(
        default=90,
        validators=[MinValueValidator(1)],
        verbose_name="Periodicidad de revisión (días)",
    )

    class Meta:
        db_table = "riesgos_control"
        verbose_name = "Control Anexo A"
        verbose_name_plural = "Controles Anexo A"
        ordering = ["codigo_sim"]
        constraints = [
            CheckConstraint(
                condition=Q(periodicidad_dias__gte=1),
                name="chk_control_periodicidad_pos",
            ),
        ]

    def clean(self):
        super().clean()
        validar_codigo_anexo_a_oficial(self.codigo_anexo_a, self.dominio)

    def __str__(self) -> str:
        return f"{self.codigo_sim} ({self.codigo_anexo_a}) - {self.nombre}"


class EscenarioRiesgo(models.Model):
    ESTADO_EN_ELABORACION = "EN_ELABORACION"
    ESTADO_ACTIVO = "ACTIVO"
    ESTADO_CERRADO = "CERRADO"
    ESTADOS_CHOICES = [
        (ESTADO_EN_ELABORACION, "En elaboración"),
        (ESTADO_ACTIVO, "Activo"),
        (ESTADO_CERRADO, "Cerrado"),
    ]

    codigo_sim = models.CharField(max_length=30, unique=True, verbose_name="Código SIM")
    nombre = models.CharField(max_length=250, verbose_name="Nombre del escenario")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")
    activo = models.ForeignKey(
        "activos.Activo",
        on_delete=models.PROTECT,
        related_name="escenarios",
        verbose_name="Activo",
    )
    amenaza = models.ForeignKey(
        Amenaza,
        on_delete=models.PROTECT,
        related_name="escenarios",
        verbose_name="Amenaza",
    )
    vulnerabilidad = models.ForeignKey(
        Vulnerabilidad,
        on_delete=models.PROTECT,
        related_name="escenarios",
        verbose_name="Vulnerabilidad",
    )
    estado = models.CharField(
        max_length=20,
        choices=ESTADOS_CHOICES,
        default=ESTADO_EN_ELABORACION,
        verbose_name="Estado",
    )
    trimestre = models.CharField(
        max_length=20,
        default="2026-Q1",
        verbose_name="Trimestre",
    )
    controles = models.ManyToManyField(
        Control,
        through="EscenarioControl",
        related_name="escenarios",
        blank=True,
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="escenarios_creados",
        null=True,
        blank=True,
        verbose_name="Creado por",
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "riesgos_escenarioriesgo"
        verbose_name = "Escenario de Riesgo"
        verbose_name_plural = "Escenarios de Riesgo"
        ordering = ["codigo_sim"]
        constraints = [
            UniqueConstraint(
                fields=["activo", "amenaza", "vulnerabilidad"],
                condition=Q(estado="ACTIVO"),
                name="uq_escenario_activo_triada",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.codigo_sim} - {self.nombre}"


class EscenarioControl(models.Model):
    escenario = models.ForeignKey(
        EscenarioRiesgo,
        on_delete=models.CASCADE,
        related_name="escenario_controles",
        verbose_name="Escenario de riesgo",
    )
    control = models.ForeignKey(
        Control,
        on_delete=models.CASCADE,
        related_name="escenario_controles",
        verbose_name="Control",
    )
    fecha_asignacion = models.DateTimeField(auto_now_add=True)
    observaciones = models.TextField(blank=True, default="")

    class Meta:
        db_table = "riesgos_escenariocontrol"
        verbose_name = "Control asignado a Escenario"
        verbose_name_plural = "Controles asignados a Escenarios"
        constraints = [
            UniqueConstraint(
                fields=["escenario", "control"],
                name="uq_escenario_control",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.escenario.codigo_sim} <-> {self.control.codigo_sim}"


class EvaluacionRiesgo(models.Model):
    TIPO_INHERENTE = "INHERENTE"
    TIPO_RESIDUAL = "RESIDUAL"
    TIPOS_CHOICES = [
        (TIPO_INHERENTE, "Inherente"),
        (TIPO_RESIDUAL, "Residual"),
    ]

    escenario = models.ForeignKey(
        EscenarioRiesgo,
        on_delete=models.CASCADE,
        related_name="evaluaciones",
        verbose_name="Escenario de riesgo",
    )
    tipo_evaluacion = models.CharField(
        max_length=15,
        choices=TIPOS_CHOICES,
        verbose_name="Tipo de evaluación",
    )
    probabilidad = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Probabilidad (1-5)",
    )
    impacto = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Impacto (1-5)",
    )
    justificacion = models.TextField(verbose_name="Justificación técnica")
    vigente = models.BooleanField(default=True, verbose_name="Vigente")
    fecha_evaluacion = models.DateField(
        default=timezone.localdate,
        verbose_name="Fecha de evaluación",
    )
    evaluador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="evaluaciones_realizadas",
        null=True,
        blank=True,
        verbose_name="Evaluador",
    )
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "riesgos_evaluacionriesgo"
        verbose_name = "Evaluación de Riesgo"
        verbose_name_plural = "Evaluaciones de Riesgo"
        ordering = ["-fecha_evaluacion", "-id"]
        constraints = [
            CheckConstraint(
                condition=Q(probabilidad__gte=1, probabilidad__lte=5),
                name="chk_eval_prob_1_5",
            ),
            CheckConstraint(
                condition=Q(impacto__gte=1, impacto__lte=5),
                name="chk_eval_imp_1_5",
            ),
            CheckConstraint(
                condition=~Q(justificacion=""),
                name="chk_eval_justificacion_no_vacia",
            ),
            UniqueConstraint(
                fields=["escenario", "tipo_evaluacion"],
                condition=Q(vigente=True),
                name="uq_eval_vigente_por_escenario_tipo",
            ),
        ]

    @property
    def puntaje(self) -> int:
        return self.probabilidad * self.impacto

    @property
    def zona(self) -> str:
        return clasificar_zona_riesgo(self.puntaje)

    def clean(self):
        super().clean()
        if not self.justificacion or not self.justificacion.strip():
            raise ValidationError({"justificacion": "La justificación textual es obligatoria (RN05)."})
        if self.tipo_evaluacion == self.TIPO_RESIDUAL and self.escenario_id:
            if not EscenarioControl.objects.filter(escenario_id=self.escenario_id).exists():
                raise ValidationError(
                    "La evaluación residual exige al menos un control vinculado al escenario (RN05)."
                )

    def __str__(self) -> str:
        return (
            f"{self.escenario.codigo_sim} [{self.tipo_evaluacion}] "
            f"P={self.probabilidad} x I={self.impacto} = {self.puntaje}"
        )


class TratamientoRiesgo(models.Model):
    TIPO_MITIGAR = "MITIGAR"
    TIPO_ACEPTAR = "ACEPTAR"
    TIPO_EVITAR = "EVITAR"
    TIPO_TRANSFERIR = "TRANSFERIR"
    TIPOS_CHOICES = [
        (TIPO_MITIGAR, "Mitigar"),
        (TIPO_ACEPTAR, "Aceptar"),
        (TIPO_EVITAR, "Evitar"),
        (TIPO_TRANSFERIR, "Transferir"),
    ]

    ESTADO_PENDIENTE = "PENDIENTE_APROBACION"
    ESTADO_APROBADO = "APROBADO"
    ESTADO_RECHAZADO = "RECHAZADO"
    ESTADO_EN_EJECUCION = "EN_EJECUCION"
    ESTADO_COMPLETADO = "COMPLETADO"
    ESTADOS_CHOICES = [
        (ESTADO_PENDIENTE, "Pendiente de aprobación"),
        (ESTADO_APROBADO, "Aprobado"),
        (ESTADO_RECHAZADO, "Rechazado"),
        (ESTADO_EN_EJECUCION, "En ejecución"),
        (ESTADO_COMPLETADO, "Completado"),
    ]

    escenario = models.ForeignKey(
        EscenarioRiesgo,
        on_delete=models.CASCADE,
        related_name="tratamientos",
        verbose_name="Escenario de riesgo",
    )
    tipo_tratamiento = models.CharField(
        max_length=15,
        choices=TIPOS_CHOICES,
        verbose_name="Tipo de tratamiento",
    )
    descripcion = models.TextField(blank=True, default="", verbose_name="Plan de tratamiento")
    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tratamientos_asignados",
        null=True,
        blank=True,
        verbose_name="Responsable",
    )
    fecha_objetivo = models.DateField(null=True, blank=True, verbose_name="Fecha objetivo")
    aprobado_gerencia = models.BooleanField(default=False, verbose_name="Aprobado por Gerencia")
    aprobado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tratamientos_aprobados",
        null=True,
        blank=True,
        verbose_name="Aprobado por",
    )
    fecha_aprobacion = models.DateTimeField(null=True, blank=True)
    estado = models.CharField(
        max_length=25,
        choices=ESTADOS_CHOICES,
        default=ESTADO_EN_EJECUCION,
        verbose_name="Estado",
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "riesgos_tratamientoriesgo"
        verbose_name = "Tratamiento de Riesgo"
        verbose_name_plural = "Tratamientos de Riesgo"
        ordering = ["-fecha_creacion"]

    def __str__(self) -> str:
        return f"{self.escenario.codigo_sim} - {self.tipo_tratamiento} ({self.estado})"
