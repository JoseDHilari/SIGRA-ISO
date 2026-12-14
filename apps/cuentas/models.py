from django.contrib.auth.models import AbstractUser
from django.db import models


class Rol(models.Model):
    GERENCIA_GENERAL = "GERENCIA_GENERAL"
    OFICIAL_SEGURIDAD = "OFICIAL_SEGURIDAD"
    AUDITOR_INTERNO = "AUDITOR_INTERNO"
    JEFE_TI_CUSTODIO = "JEFE_TI_CUSTODIO"
    ADMINISTRADOR_SISTEMA = "ADMINISTRADOR_SISTEMA"

    CODIGOS_ROL = [
        (GERENCIA_GENERAL, "Gerencia General"),
        (OFICIAL_SEGURIDAD, "Oficial de Seguridad"),
        (AUDITOR_INTERNO, "Auditor Interno"),
        (JEFE_TI_CUSTODIO, "Jefe de TI / Custodio"),
        (ADMINISTRADOR_SISTEMA, "Administrador del Sistema"),
    ]

    codigo = models.CharField(
        max_length=40,
        unique=True,
        choices=CODIGOS_ROL,
        verbose_name="Código de rol",
    )
    nombre = models.CharField(max_length=100, unique=True, verbose_name="Nombre")
    descripcion = models.TextField(blank=True, default="", verbose_name="Descripción")

    class Meta:
        db_table = "cuentas_rol"
        verbose_name = "Rol"
        verbose_name_plural = "Roles"
        ordering = ["codigo"]

    def __str__(self) -> str:
        return self.nombre


class Usuario(AbstractUser):
    rol = models.ForeignKey(
        Rol,
        on_delete=models.PROTECT,
        related_name="usuarios",
        null=True,
        blank=True,
        verbose_name="Rol RBAC",
    )
    area = models.CharField(
        max_length=100,
        default="General",
        verbose_name="Área organizacional",
    )

    class Meta:
        db_table = "cuentas_usuario"
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ["username"]

    @property
    def rol_codigo(self) -> str:
        return self.rol.codigo if self.rol_id else ""

    @property
    def es_gerencia(self) -> bool:
        return self.rol_codigo == Rol.GERENCIA_GENERAL

    @property
    def es_oficial_seguridad(self) -> bool:
        return self.rol_codigo == Rol.OFICIAL_SEGURIDAD

    @property
    def es_auditor_interno(self) -> bool:
        return self.rol_codigo == Rol.AUDITOR_INTERNO

    @property
    def es_custodio(self) -> bool:
        return self.rol_codigo == Rol.JEFE_TI_CUSTODIO

    @property
    def es_admin_sistema(self) -> bool:
        return self.rol_codigo == Rol.ADMINISTRADOR_SISTEMA

    def __str__(self) -> str:
        rol_txt = self.rol.nombre if self.rol_id else "Sin rol"
        return f"{self.username} ({rol_txt})"
