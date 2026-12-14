from django.db import models


class VistaEscenarioRiesgoVig(models.Model):
    """
    Vista SQL: vista_escenarioriesgovig
    Grano: 1 fila por escenario de riesgo en estado ACTIVO.
    Calcula R_inh, R_res, R_vig, RR% y los 5 criterios C1..C5 del vector ROA.
    """

    escenario_id = models.BigIntegerField(primary_key=True)
    codigo_sim = models.CharField(max_length=30)
    nombre_escenario = models.CharField(max_length=250)
    trimestre = models.CharField(max_length=20)
    activo_id = models.BigIntegerField()
    activo_codigo_sim = models.CharField(max_length=30)
    activo_nombre = models.CharField(max_length=200)
    area = models.CharField(max_length=100)
    categoria_id = models.BigIntegerField()
    categoria_nombre = models.CharField(max_length=120)
    r_inh = models.IntegerField(null=True)
    prob_inh = models.IntegerField(null=True)
    imp_inh = models.IntegerField(null=True)
    r_res = models.IntegerField(null=True)
    prob_res = models.IntegerField(null=True)
    imp_res = models.IntegerField(null=True)
    r_vig = models.IntegerField(null=True)
    rr_pct = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    estado_reevaluacion = models.CharField(max_length=40)
    c1_r_vig = models.IntegerField(null=True)
    c2_v_activo = models.IntegerField()
    c3_s_hall = models.IntegerField()
    c4_n_venc = models.IntegerField()
    fecha_ultima_eval = models.DateField(null=True)
    c5_d_antig = models.IntegerField()
    controles_vinculados = models.IntegerField()
    tiene_tratamiento_aprobado = models.BooleanField()

    class Meta:
        managed = False
        db_table = "vista_escenarioriesgovig"
        ordering = ["-c1_r_vig", "-c2_v_activo", "-c3_s_hall", "-c4_n_venc", "-c5_d_antig"]


class VistaEfectividadControl(models.Model):
    """
    Vista SQL: vista_efectividadcontrol
    Grano: 1 fila por control del Anexo A de ISO/IEC 27001:2022.
    """

    control_id = models.BigIntegerField(primary_key=True)
    codigo_sim = models.CharField(max_length=30)
    codigo_anexo_a = models.CharField(max_length=15)
    nombre = models.CharField(max_length=250)
    dominio = models.CharField(max_length=5)
    estado = models.CharField(max_length=25)
    fecha_ultima_revision = models.DateField(null=True)
    periodicidad_dias = models.IntegerField()
    escenarios_asociados = models.IntegerField()
    fecha_proxima_revision = models.DateField(null=True)
    dias_para_revision = models.IntegerField(null=True)
    revision_vencida = models.BooleanField()
    hallazgos_abiertos = models.IntegerField()

    class Meta:
        managed = False
        db_table = "vista_efectividadcontrol"
        ordering = ["codigo_sim"]


class VistaHallazgoAccion(models.Model):
    """
    Vista SQL: vista_hallazgoaccion
    Grano: 1 fila por acción correctiva.
    """

    accion_id = models.BigIntegerField(primary_key=True)
    accion_codigo_sim = models.CharField(max_length=30)
    estado_acc = models.CharField(max_length=30)
    fecha_compromiso = models.DateField()
    fecha_cierre = models.DateField(null=True)
    evidencia = models.CharField(max_length=255)
    id_responsable = models.BigIntegerField()
    id_verificador = models.BigIntegerField(null=True)
    hallazgo_id = models.BigIntegerField()
    hallazgo_codigo_sim = models.CharField(max_length=30)
    severidad = models.CharField(max_length=15)
    estado_hal = models.CharField(max_length=20)
    auditoria_id = models.BigIntegerField()
    periodo = models.CharField(max_length=20)
    control_id = models.BigIntegerField(null=True)
    escenario_id = models.BigIntegerField(null=True)
    id_auditor = models.BigIntegerField()
    dias_atraso = models.IntegerField()
    vencida = models.BooleanField()
    tiene_evidencia = models.BooleanField()
    sod_cumplido = models.BooleanField()

    class Meta:
        managed = False
        db_table = "vista_hallazgoaccion"
        ordering = ["accion_codigo_sim"]


class VistaActividadCriticaBitacora(models.Model):
    """
    Vista SQL: vista_actividadcriticabitacora
    Grano: 1 fila por evento crítico en BitacoraOperacion (IND11).
    """

    bitacora_id = models.BigIntegerField(primary_key=True)
    fecha_hora = models.DateTimeField()
    usuario = models.CharField(max_length=150)
    rol = models.CharField(max_length=100)
    ip = models.GenericIPAddressField(null=True)
    entidad = models.CharField(max_length=100)
    pk_entidad = models.CharField(max_length=64)
    operacion = models.CharField(max_length=60)
    resultado = models.CharField(max_length=60)

    class Meta:
        managed = False
        db_table = "vista_actividadcriticabitacora"
        ordering = ["-fecha_hora"]
