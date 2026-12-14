from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils import timezone


class BitacoraQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionDenied(
            "RN12: BitacoraOperacion es inmutable (append-only). Operación UPDATE prohibida."
        )

    def delete(self):
        raise PermissionDenied(
            "RN12: BitacoraOperacion es inmutable (append-only). Operación DELETE prohibida."
        )


class BitacoraManager(models.Manager):
    def get_queryset(self):
        return BitacoraQuerySet(self.model, using=self._db)


class BitacoraOperacion(models.Model):
    fecha_hora = models.DateTimeField(
        default=timezone.now,
        db_index=True,
        verbose_name="Fecha y hora (America/Lima)",
    )
    usuario = models.CharField(max_length=150, verbose_name="Usuario")
    rol = models.CharField(max_length=100, blank=True, default="", verbose_name="Rol")
    ip = models.GenericIPAddressField(null=True, blank=True, verbose_name="Dirección IP")
    entidad = models.CharField(max_length=100, verbose_name="Entidad afectada")
    pk_entidad = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="PK de entidad",
    )
    operacion = models.CharField(max_length=60, verbose_name="Operación")
    resultado = models.CharField(max_length=60, verbose_name="Resultado")
    payload_previo = models.JSONField(null=True, blank=True, verbose_name="Payload previo")
    payload_nuevo = models.JSONField(null=True, blank=True, verbose_name="Payload nuevo")

    objects = BitacoraManager()

    class Meta:
        db_table = "bitacora_bitacoraoperacion"
        verbose_name = "Registro de Bitácora"
        verbose_name_plural = "Bitácora de Operaciones"
        ordering = ["-fecha_hora", "-id"]
        indexes = [
            models.Index(fields=["entidad", "operacion"], name="idx_bitacora_entidad_op"),
            models.Index(fields=["resultado"], name="idx_bitacora_resultado"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None and not self._state.adding:
            raise PermissionDenied(
                "RN12: BitacoraOperacion es inmutable (append-only). Operación UPDATE prohibida."
            )
        if kwargs.get("force_update"):
            raise PermissionDenied(
                "RN12: BitacoraOperacion es inmutable (append-only). force_update prohibido."
            )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied(
            "RN12: BitacoraOperacion es inmutable (append-only). Operación DELETE prohibida."
        )

    def __str__(self) -> str:
        return f"[{self.fecha_hora:%Y-%m-%d %H:%M:%S}] {self.usuario} {self.operacion} {self.entidad} ({self.resultado})"
