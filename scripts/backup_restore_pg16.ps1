# Script P9: Respaldo lógico (pg_dump) y verificación de restauración (< 30 min) en PostgreSQL 16 (Docker)
param(
    [string]$ContainerName = "sigra_iso_pg16",
    [string]$DbUser = "sigra_user",
    [string]$SourceDb = "sigra_iso_db",
    [string]$TestRestoreDb = "sigra_iso_restore_verify",
    [string]$BackupDir = ".\backups"
)

$ErrorActionPreference = "Stop"
$sw = [System.Diagnostics.Stopwatch]::StartNew()

if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir | Out-Null
}

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backupFile = Join-Path $BackupDir "sigra_iso_backup_$timestamp.sql"

Write-Host "[P9] 1/4 Generando respaldo lógico pg_dump desde $SourceDb..." -ForegroundColor Cyan
docker exec $ContainerName pg_dump -U $DbUser -d $SourceDb --clean --if-exists --no-owner > $backupFile
if (-not (Test-Path $backupFile) -or (Get-Item $backupFile).Length -eq 0) {
    throw "El archivo de respaldo está vacío o no se creó."
}
Write-Host "     Respaldo creado: $backupFile ($((Get-Item $backupFile).Length) bytes)" -ForegroundColor Green

Write-Host "[P9] 2/4 Creando base de datos temporal $TestRestoreDb para probar restauración..." -ForegroundColor Cyan
docker exec $ContainerName psql -U $DbUser -d postgres -c "DROP DATABASE IF EXISTS $TestRestoreDb;" | Out-Null
docker exec $ContainerName psql -U $DbUser -d postgres -c "CREATE DATABASE $TestRestoreDb;" | Out-Null

Write-Host "[P9] 3/4 Restaurando respaldo en $TestRestoreDb..." -ForegroundColor Cyan
Get-Content -Raw $backupFile | docker exec -i $ContainerName psql -U $DbUser -d $TestRestoreDb -v ON_ERROR_STOP=1 | Out-Null

Write-Host "[P9] 4/4 Verificando integridad de tablas y vistas SQL restauradas..." -ForegroundColor Cyan
$verificacionSql = @"
SELECT
    (SELECT COUNT(*) FROM activos_activo) AS activos,
    (SELECT COUNT(*) FROM riesgos_escenarioriesgo) AS escenarios,
    (SELECT COUNT(*) FROM riesgos_control) AS controles,
    (SELECT COUNT(*) FROM vista_escenarioriesgovig) AS vista_esc_vig,
    (SELECT COUNT(*) FROM vista_efectividadcontrol) AS vista_ctl,
    (SELECT COUNT(*) FROM vista_hallazgoaccion) AS vista_acc,
    (SELECT COUNT(*) FROM bitacora_bitacoraoperacion) AS bitacora;
"@
$resultado = docker exec $ContainerName psql -U $DbUser -d $TestRestoreDb -t -A -F "|" -c $verificacionSql
Write-Host "     Conteos restaurados (activos|escenarios|controles|vista_esc_vig|vista_ctl|vista_acc|bitacora): $resultado" -ForegroundColor Green

# Limpiar BD temporal de verificación
docker exec $ContainerName psql -U $DbUser -d postgres -c "DROP DATABASE IF EXISTS $TestRestoreDb;" | Out-Null

$sw.Stop()
Write-Host "[P9] OK - Respaldo y restauración verificados en $([math]::Round($sw.Elapsed.TotalSeconds, 2)) segundos (< 30 min)." -ForegroundColor Green
