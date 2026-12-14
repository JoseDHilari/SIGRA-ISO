# SPEC_MVP_SIGRA_ISO.md — Especificación Técnica del MVP

## 1. Resumen del Proyecto
- **Nombre:** SIGRA-ISO (Sistema de Auditoría de Seguridad y Gestión de Riesgos bajo ISO/IEC 27001:2022 con Priorización Multicriterio Explicable).
- **Organización simulada:** Cooperativa de Ahorro y Crédito «Fortaleza» (Puno, Perú; >15 000 socios simulados).
- **Objetivo del MVP:** Centralizar el inventario de activos C-I-A, la evaluación determinista de riesgos inherentes y residuales, el catálogo de controles del Anexo A de ISO/IEC 27001:2022, las auditorías internas con cierre verificado bajo segregación de funciones (SoD), el motor de priorización multicriterio (ROA), el tablero gerencial (MIS) de 11 indicadores exportables a CSV y la bitácora inmutable *append-only*.
- **Restricción legal y ética (Ley N.º 29733):** 100 % datos sintéticos con prefijo `SIM-`. Ningún dato real de socios ni conexión con sistemas bancarios reales.

---

## 2. Stack Tecnológico y Arquitectura en 5 Capas
Arquitectura web monolítica modular (MVT + *Service Layer*) desplegada localmente en red LAN con software libre:

1. **Capa de Presentación (Cliente Web):** HTML5, Bootstrap 5 (interfaz en español diferenciada para 5 roles) y Chart.js (matriz de calor 5×5 e indicadores `IND01–IND11`).
2. **Capa de Integración y Servicios:** Vistas y enrutador HTTP de Django 5.x, endpoints internos REST/JSON (para actualización asíncrona con `fetch()` en Chart.js sin recargar la página) y servicio nativo de exportación CSV trazable (con fecha de corte, filtros activos y usuario emisor).
3. **Capa de Aplicación y Lógica de Negocio:** Python 3.11+ y Django 5.x con *Service Layer* (`services.py`) que encapsula las reglas `RN01–RN12`, el validador SoD, el motor determinista DSS (ROA y Reducción Relativa) y la consolidación MIS.
4. **Capa de Datos:** PostgreSQL 16 con integridad ACID, restricciones `CHECK` (1–5), índices únicos parciales, 4 vistas SQL con grano explícito (`managed = False` en Django) y tabla inmutable `BitacoraOperacion` en `JSONB`.
5. **Servicios Transversales:** Seguridad RBAC/SoD en servidor (`HTTP 403`), hash PBKDF2/Argon2, protección CSRF, trazabilidad forense *append-only*, respaldo lógico (`< 30 min`) y semilla reproducible `seed_sigra_sim.py`.

### 2.1 Estructura Modular de Carpetas (`SIGRA_ISO/`)
```text
SIGRA_ISO/
├── SPEC_MVP_SIGRA_ISO.md
├── manage.py
├── requirements.txt
├── config/                  # settings.py, urls.py, wsgi.py
├── templates/               # Base Bootstrap 5, navbar por rol, vistas por app
├── static/                  # js/ (Chart.js + fetch asíncrono) y css/
└── apps/
    ├── cuentas/             # Usuario, Rol, autenticación, decoradores RBAC/SoD
    ├── activos/             # CategoriaActivo, Activo y cálculo V(a) = max(C, I, A)
    ├── riesgos/             # Amenaza, Vulnerabilidad, Escenario, Evaluación, Control, Tratamiento
    ├── auditoria/           # Auditoria, Hallazgo, AccionCorrectiva (+Evidencia) y RN08/RN09
    ├── analitica/           # Vistas SQL (managed=False), motor ROA, IND01-IND11, JSON y CSV
    └── bitacora/            # BitacoraOperacion (JSONB append-only), signals y seed_sigra_sim
```

---

## 3. Roles y Matriz RBAC / Segregación de Funciones (SoD)
Validar estrictamente en servidor (decoradores/middleware + restricciones en servicios). Toda violación devuelve `HTTP 403` y registra el evento en `BitacoraOperacion`:

1. **Gerencia General:** Consulta dashboard, filtra `IND01–IND11`, exporta CSV y aprueba/rechaza la aceptación de riesgos Altos o Críticos (`RN07`). *Restricción:* No edita activos, puntajes `P × I` ni cierra hallazgos.
2. **Oficial de Seguridad:** Gestiona catálogo de activos C-I-A, escenarios de riesgo, evaluaciones inherente/residual, controles Anexo A y planes de tratamiento. *Restricción:* No registra hallazgos de auditoría ni verifica cierres.
3. **Auditor Interno:** Planifica auditorías, registra hallazgos, revisa evidencias y aprueba o rechaza el cierre de acciones correctivas. *Restricción:* No modifica activos, riesgos ni controles; no puede ser ejecutor de acciones (`RN08`).
4. **Jefe de TI / Custodio:** Registra activos bajo su custodia, consulta riesgos asignados, ejecuta acciones correctivas y adjunta evidencias. *Restricción:* No puede aprobar/cerrar sus propias acciones (`RN09`) ni alterar escalas.
5. **Administrador del Sistema:** Gestiona cuentas, roles, catálogos base y respaldos. *Restricción:* Sin permisos para crear, calificar, aprobar o cerrar registros de riesgos o auditorías.

---

## 4. Modelo de Datos (15 Entidades en PostgreSQL 16)
1. `Usuario` (extiende `AbstractUser` con `rol` y `area`)
2. `Rol`
3. `CategoriaActivo`
4. `Activo` (`codigo_sim` UNIQUE, `val_c`, `val_i`, `val_a` con `CHECK` 1..5, `custodio` FK)
5. `Amenaza` (catálogo MAGERIT v3.0 / NIST SP 800-30)
6. `Vulnerabilidad`
7. `EscenarioRiesgo` (`codigo_sim` UNIQUE, FK a `Activo`, `Amenaza`, `Vulnerabilidad`, `estado` incluyendo `'EN_ELABORACION'` y `'ACTIVO'`; impedir duplicados activos idénticos)
8. `EvaluacionRiesgo` (`tipo_evaluacion` en `{INHERENTE, RESIDUAL}`, `probabilidad` 1..5, `impacto` 1..5, `justificacion` NOT NULL no vacía, `vigente` BOOL, `fecha_evaluacion`; índice único parcial `WHERE vigente = TRUE` por escenario y tipo)
9. `TratamientoRiesgo` (`tipo_tratamiento` en `{MITIGAR, ACEPTAR, EVITAR, TRANSFERIR}`, `aprobado_gerencia` BOOL, `aprobado_por` FK nullable)
10. `Control` (`codigo_sim`, `codigo_anexo_a` formato `A.x.y`, dominio A.5/A.6/A.7/A.8, estado `{PROPUESTO, EN_IMPLEMENTACION, IMPLEMENTADO, VERIFICADO}`, `fecha_ultima_revision`, `periodicidad_dias`)
11. `EscenarioControl` (tabla puente N:M entre `EscenarioRiesgo` y `Control`)
12. `Auditoria` (alcance, periodo/trimestre, criterios ISO 27001, estado, `id_auditor`)
13. `Hallazgo` (`codigo_sim`, `severidad` en `{MAYOR, MENOR, OBSERVACION}`, `estado_hal`, FK a `Auditoria`, `Control`, `EscenarioRiesgo`, `id_auditor`)
14. `AccionCorrectiva` (`codigo_sim`, `id_hallazgo` FK, `id_responsable` FK, `id_verificador` FK nullable, `fecha_compromiso` NOT NULL, `fecha_cierre` nullable, `evidencia` archivo/ruta, `estado_acc`)
15. `BitacoraOperacion` (`fecha_hora` en `America/Lima`, `usuario`, `rol`, `ip`, `entidad`, `pk_entidad`, `operacion`, `resultado`, `payload_previo` JSONB, `payload_nuevo` JSONB; *append-only*)

### 4.1 Vistas SQL con Grano Explícito en PostgreSQL 16 (Evitar *fan-trap*)
Crear mediante migración SQL (`migrations.RunSQL`) y mapear en `apps/analitica/models.py` con `managed = False`:

- **`Vista_EscenarioRiesgoVig`:** Grano = 1 fila por escenario activo. Calcula `R_inh`, `R_res`, `R_vig`, `RR%` y los 5 criterios `C1..C5` del vector ROA.
  - **Nota crítica de PostgreSQL 16:** Usar **`GREATEST(a.val_c, a.val_i, a.val_a)`** (NO `MAX(...)`) para calcular el valor intrínseco del activo `C2_V_activo`. Usar agregaciones condicionales (`MAX(CASE ...)` y `COUNT(DISTINCT ...)`) para evitar duplicaciones por relaciones N:M.
- **`Vista_EfectividadControl`:** Grano = 1 fila por control del Anexo A (escenarios asociados, estado, días para revisión, hallazgos abiertos).
- **`Vista_HallazgoAccion`:** Grano = 1 fila por acción correctiva (severidad del hallazgo origen, días de atraso/holgura, evidencia, verificación SoD).

---

## 5. Reglas de Negocio Críticas (RN01–RN12)
- **RN01–RN02:** `C, I, A, P, I` enteros de `1` a `5`. Valor del activo: `V(a) = max(C, I, A)`.
- **RN03–RN04:** `R = P × I` (1..25). Zonas: `Bajo` (1–4), `Medio` (5–9), `Alto` (10–16), `Crítico` (17–25).
- **RN05–RN06:** La evaluación residual exige al menos un control vinculado y justificación textual; nunca sobrescribe la inherente. Sin evaluación residual, el estado es `"Sin reevaluación residual"` (nunca imputar 0) y `R_vig = R_inh`.
- **RN07:** Si `tipo_tratamiento == 'ACEPTAR'` y `R_vig >= 10`, queda pendiente hasta aprobación explícita de `Gerencia General`.
- **RN08 (SoD 1):** En `AccionCorrectiva`, `id_responsable != hallazgo.id_auditor`.
- **RN09 (SoD 2):** El cierre verificado exige evidencia adjunta no vacía, `id_verificador != id_responsable` y rol `Auditor Interno`.
- **RN10–RN11:** Control o acción pasa a `Vencido` si `fecha_actual > fecha_revision/fecha_compromiso` sin cierre verificado.
- **RN12 (Inmutabilidad y preservación ante rollbacks):**
  - `BitacoraOperacion` rechaza `UPDATE` y `DELETE` desde el ORM (`save()`/`delete()` sobreescritos) y mediante revocación de permisos SQL.
  - **Nota crítica de transacciones:** Las validaciones SoD (`RN07`, `RN08`, `RN09`) deben ejecutarse **antes** de abrir `transaction.atomic()` (o escribir el evento `BLOQUEADO_HTTP_403` fuera de la transacción revertida) para garantizar que el intento denegado **nunca se borre por rollback**.

---

## 6. Motor Avanzado DSS (Reducción Relativa y Algoritmo ROA)
- **Riesgo vigente:** `R_vig(e) = R_res(e)` si existe residual vigente; de lo contrario `R_inh(e)`.
- **Reducción Relativa:** `RR(e) = [1 - (R_res(e) / R_inh(e))] × 100%` (cuando existen ambas).
- **Vector Lexicográfico ROA (orden descendente sin pesos subjetivos):**
  `v(e) = (C1: R_vig, C2: V(a), C3: S_hall, C4: N_venc, C5: D_antig)`
  - `C1`: Riesgo vigente (1..25).
  - `C2`: Valor del activo `V(a)` (1..5).
  - `C3`: Severidad máxima de hallazgos abiertos (`2` = NC Mayor, `1` = NC Menor, `0` = otro).
  - `C4`: Conteo de acciones correctivas abiertas vencidas.
  - `C5`: Días desde la última evaluación vigente.
- **Explicabilidad y actualización en vivo:** Cada fila del ranking muestra `C1..C5`. Al verificar un cierre de acción o registrar una evaluación, el frontend consume un endpoint interno JSON (`/api/analitica/roa-matriz/`) mediante `fetch()` para refrescar asíncronamente el ranking ROA y la matriz de calor 5×5 en Chart.js sin recargar la página.

---

## 7. Dashboard Gerencial (MIS — 11 Indicadores `IND01–IND11`)
Comparten filtros (área, categoría de activo, dominio Anexo A, trimestre), excluyen borradores (`EN_ELABORACION`), muestran `"No aplicable (sin casos en el periodo)"` ante denominadores cero y permiten exportar CSV trazable:
- `IND01`: Distribución de riesgos por zona (`Crítico, Alto, Medio, Bajo`).
- `IND02`: Riesgos críticos/altos (`R_vig >= 10`) sin plan de tratamiento aprobado.
- `IND03`: Escenarios sin evaluación vigente o expirada.
- `IND04`: Estado de implementación de controles del Anexo A.
- `IND05`: Controles con revisión periódica vencida.
- `IND06`: Hallazgos abiertos por severidad.
- `IND07`: Acciones correctivas pendientes y vencidas.
- `IND08`: Tiempo medio de cierre de hallazgos (días).
- `IND09`: Completitud de gestión de riesgos (%).
- `IND10`: Reducción relativa promedio de riesgo (%).
- `IND11`: Actividad crítica en bitácora (aprobaciones, cierres, rechazos e intentos denegados `BLOQUEADO_HTTP_403`).

---

## 8. Semilla Determinista (`python manage.py seed_sigra_sim`)
Comando idempotente que carga:
- 5 usuarios (uno por rol RBAC) con credenciales de prueba documentadas.
- 30 activos (`SIM-ACT-001` a `030`, 6 por cada una de las 5 categorías).
- 45 escenarios (`SIM-ESC-001` a `045`), incluyendo obligatoriamente:
  - **Caso `SIM-001`:** BD Core Financiero (`C=5, I=5, A=4 -> V=5`), `R_inh = 4×5 = 20` (Crítico), controles `A.5.15` y `A.8.5`, `R_res = 2×5 = 10` (Alto), `RR = 50.0%`.
  - **Empates deliberados en `R_vig = 12` (Zona Alta) para validar ROA:**
    - `SIM-ESC-014` (API Banca Móvil, `V=5`, NC Mayor abierta `C3=2`, 1 acción vencida `C4=1`, `45d`) -> **1.° lugar**.
    - `SIM-ESC-010` (Servidor de Correo, `V=5`, NC Menor abierta `C3=1`, 0 vencidas `C4=0`, `60d`) -> **2.° lugar**.
    - `SIM-ESC-019` (Equipos de Imprenta, `V=3`, sin hallazgos `C3=0`, 0 vencidas `C4=0`, `90d`) -> **3.° lugar**.
- 60 controles del Anexo A (`SIM-CTL-001` a `060`), 4 auditorías trimestrales, 25 hallazgos y 40 acciones correctivas en distintos estados.

---

## 9. Alcance Excluido (NO implementar)
Pentesting automatizado, escaneo de red, SIEM/SOC, conexión a core bancario real, simulación Monte Carlo/OpenFAIR ni aprobaciones automáticas con IA generativa.

---

## 10. Plan de Construcción Incremental en Antigravity IDE
Ejecutar fase por fase y verificar con `python manage.py test` al concluir cada una:
1. **Fase 1 (Base y Datos):** Proyecto Django, conexión PostgreSQL 16, 15 modelos, `CHECK` constraints, migración con vistas SQL (`GREATEST`), bitácora *append-only* y comando `seed_sigra_sim`.
2. **Fase 2 (Seguridad y TPS):** Login, decoradores RBAC/SoD (`RN07–RN09` con registro de `BLOQUEADO_HTTP_403` fuera de rollback), CRUDs de Activos C-I-A, Escenarios, Evaluaciones inherente/residual, Controles Anexo A, Auditorías, Hallazgos y Acciones con evidencia.
3. **Fase 3 (DSS y MIS):** Motor ROA, endpoint JSON + actualización asíncrona `fetch()` para matriz 5×5 en Chart.js, Dashboard `IND01–IND11` con filtros, alertas deterministas y exportación CSV trazable.
4. **Fase 4 (Validación P1–P9):** Pruebas automatizadas de integridad 1..5, bloqueos `HTTP 403` SoD, exactitud de `SIM-001` y desempate ROA (`ESC-014 > ESC-010 > ESC-019`), cuadre SQL vs. Dashboard y respaldo/restauración.