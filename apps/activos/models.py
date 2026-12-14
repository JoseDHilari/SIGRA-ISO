from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q


class CategoriaActivo(models.Model):
    codigo = models.CharField(max_length=30, unique=True, verbose_name="Código")
    nombre = models.CharField(max_length=120, unique=True, verbose_name="Nombre")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")

    class Meta:
        db_table = "activos_categoriaactivo"
        verbose_name = "Categoría de Activo"
        verbose_name_plural = "Categorías de Activos"
        ordering = ["codigo"]

    def __str__(self) -> str:
        return f"{self.codigo} - {self.nombre}"


class Activo(models.Model):
    codigo_sim = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="Código SIM",
        help_text="Código sintético con prefijo SIM- (Ley N.º 29733).",
    )
    nombre = models.CharField(max_length=200, verbose_name="Nombre del activo")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")
    categoria = models.ForeignKey(
        CategoriaActivo,
        on_delete=models.PROTECT,
        related_name="activos",
        verbose_name="Categoría",
    )
    area = models.CharField(max_length=100, verbose_name="Área")
    custodio = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="activos_custodiados",
        verbose_name="Custodio",
    )
    val_c = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Confidencialidad (C)",
    )
    val_i = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Integridad (I)",
    )
    val_a = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Disponibilidad (A)",
    )
    activo = models.BooleanField(default=True, verbose_name="Activo en inventario")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "activos_activo"
        verbose_name = "Activo"
        verbose_name_plural = "Activos"
        ordering = ["codigo_sim"]
        constraints = [
            CheckConstraint(
                condition=Q(val_c__gte=1, val_c__lte=5),
                name="chk_activo_val_c_1_5",
            ),
            CheckConstraint(
                condition=Q(val_i__gte=1, val_i__lte=5),
                name="chk_activo_val_i_1_5",
            ),
            CheckConstraint(
                condition=Q(val_a__gte=1, val_a__lte=5),
                name="chk_activo_val_a_1_5",
            ),
        ]

    @property
    def valor_intrinseco(self) -> int:
        """RN02: V(a) = max(C, I, A)."""
        return max(self.val_c, self.val_i, self.val_a)

    def __str__(self) -> str:
        return f"{self.codigo_sim} - {self.nombre}"
