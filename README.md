# SIGRA-ISO — Sistema de Auditoría de Seguridad y Gestión de Riesgos (ISO/IEC 27001:2022)

MVP académico/simulado para la **Cooperativa de Ahorro y Crédito «Fortaleza» (Puno, Perú)**. Centraliza el inventario de activos C-I-A, la evaluación determinista de riesgos inherentes y residuales, el catálogo de controles del Anexo A de ISO/IEC 27001:2022, auditorías internas con cierre verificado bajo segregación de funciones (SoD), motor de priorización multicriterio explicable (**ROA**), tablero gerencial (**MIS** de 11 indicadores `IND01–IND11` exportables a CSV trazable) y bitácora forense inmutable *append-only*.

> **Nota legal y ética (Ley N.º 29733):** Todos los datos del sistema son **100 % sintéticos** con prefijo `SIM-`. No utiliza datos reales de socios ni conexiones a sistemas bancarios reales.

---

## Stack Tecnológico

- **Backend:** Python 3.11+ · Django 5.2 (MVT + *Service Layer*)
- **Base de Datos:** PostgreSQL 16 (via Docker Compose) con restricciones `CHECK` (1..5), índices únicos parciales, 4 vistas SQL (`managed = False`) y trigger *append-only* en `BitacoraOperacion`
- **Frontend:** HTML5 · Bootstrap 5 · Chart.js (actualización asíncrona con `fetch()`)
- **Seguridad:** RBAC/SoD en servidor (`HTTP 403` + registro forense fuera de rollback), Argon2/PBKDF2, protección CSRF

---

## Estructura del Proyecto

```text
SIGRA_ISO/
├── manage.py
├── requirements.txt
├── docker-compose.yml        # PostgreSQL 16 local reproducible
├── .env.example              # Plantilla de variables de entorno
├── SPEC_MVP_SIGRA_ISO.md     # Especificación técnica del MVP
├── config/                   # settings.py, urls.py, wsgi.py
├── templates/                # Vistas HTML5 / Bootstrap 5 por módulo
├── static/                   # JS (Chart.js + fetch asíncrono) y CSS
├── scripts/                  # Script P9 de respaldo y restauración pg_dump/psql
└── apps/
    ├── cuentas/              # Usuario, Rol, login y decoradores RBAC/SoD
    ├── activos/              # CategoriaActivo, Activo y V(a) = max(C, I, A)
    ├── riesgos/              # Amenazas, Vulnerabilidades, Escenarios, Evaluaciones, Controles, Tratamientos
    ├── auditoria/            # Auditorías, Hallazgos, Acciones Correctivas (+Evidencia) y RN08/RN09
    ├── analitica/            # 4 vistas SQL (managed=False), motor ROA, IND01-IND11, API JSON y CSV
    └── bitacora/             # BitacoraOperacion (JSONB append-only) y comando seed_sigra_sim
```

---

## Requisitos Previos

1. **Python 3.11 o superior** (verificado con Python 3.13)
2. **Git** (Git Bash o terminal)
3. **Docker Desktop** (para levantar PostgreSQL 16 sin instalar el motor localmente)

---

## Guía Rápida de Instalación y Ejecución (Equipo)

### 1. Clonar el repositorio
```bash
git clone <URL_DEL_REPOSITORIO>
cd SIGRA_ISO
```

### 2. Configurar variables de entorno
Copia la plantilla `.env.example` a `.env` (los valores por defecto ya coinciden con `docker-compose.yml`):

- **Git Bash / Linux / macOS:**
  ```bash
  cp .env.example .env
  ```
- **Windows PowerShell:**
  ```powershell
  Copy-Item .env.example .env
  ```

### 3. Crear el entorno virtual e instalar dependencias
- **Git Bash (Windows):**
  ```bash
  python -m venv .venv
  source .venv/Scripts/activate
  pip install -r requirements.txt
  ```
- **Windows PowerShell:**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- **Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

### 4. Levantar PostgreSQL 16 con Docker
Asegúrate de tener **Docker Desktop abierto** y ejecuta:
```bash
docker compose up -d --wait
```

### 5. Ejecutar migraciones y cargar la semilla determinista (`SIM-`)
```bash
python manage.py migrate
python manage.py seed_sigra_sim
```
*(El comando `seed_sigra_sim` es idempotente: crea 5 usuarios RBAC, 30 activos, 60 controles del Anexo A, 45 escenarios —incluyendo `SIM-001` y los empates ROA `SIM-ESC-014`, `SIM-ESC-010`, `SIM-ESC-019`—, 4 auditorías, 25 hallazgos y 40 acciones correctivas).*

### 6. Iniciar el servidor de desarrollo
```bash
python manage.py runserver 127.0.0.1:8000
```
Abre en tu navegador:
- **Inicio / Login:** http://127.0.0.1:8000
- **Dashboard Gerencial MIS y Motor ROA:** http://127.0.0.1:8000/analitica/dashboard/
- **API JSON (Matriz 5×5 + ROA):** http://127.0.0.1:8000/api/analitica/roa-matriz/
- **Bitácora Forense:** http://127.0.0.1:8000/bitacora/

---

## Credenciales de Prueba (5 Roles RBAC)

Todos los usuarios de prueba usan la contraseña **`SigraSim2026!`**:

| Usuario | Rol RBAC | Permisos principales |
|---|---|---|
| `gerencia_sim` | Gerencia General | Consulta Dashboard MIS/ROA, exporta CSV y aprueba/rechaza aceptación de riesgos (`R_vig >= 10`, RN07) |
| `oficial_sim` | Oficial de Seguridad | Gestiona activos C-I-A, escenarios, evaluaciones inherente/residual, controles Anexo A y tratamientos |
| `auditor_sim` | Auditor Interno | Planifica auditorías, registra hallazgos y verifica/rechaza cierres de acciones correctivas (RN08/RN09) |
| `custodio_sim` | Jefe de TI / Custodio | Registra activos bajo su custodia y adjunta evidencias documentales en acciones correctivas |
| `admin_sim` | Administrador del Sistema | Gestiona cuentas, roles y catálogos base (sin acceso operativo a riesgos/auditorías) |

---

## Pruebas Automatizadas y Respaldo (Validación P1–P9)

- **Suite completa de pruebas (23 tests — Fases 1–4 y P1–P8):**
  ```bash
  python manage.py test -v 2
  ```
- **Prueba real de respaldo y restauración lógica en PostgreSQL 16 (P9 — PowerShell):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\backup_restore_pg16.ps1
  ```

---

## Detener el Entorno (sin perder datos)

Presiona `Ctrl + C` en la terminal de Django y luego ejecuta:
```bash
docker compose down
```
*(El volumen `sigra_pgdata` conserva la base de datos. Para borrarlo completamente usa `docker compose down -v`).*
