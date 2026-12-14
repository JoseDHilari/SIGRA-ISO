"""
Script RNF02 / P9: Prueba de rendimiento con 5 sesiones concurrentes sobre SIGRA-ISO.
Valida que el percentil 95 (p95) de respuesta en /api/analitica/roa-matriz/ y
/analitica/dashboard/ sea inferior a 2.5 segundos.

Uso (con el servidor Django corriendo en http://127.0.0.1:8000):
    python scripts/test_rendimiento_p95.py
"""
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import HTTPCookieProcessor, Request, build_opener
from urllib.parse import urlencode
from http.cookiejar import CookieJar
import re

BASE_URL = "http://127.0.0.1:8000"
PASSWORD = "SigraSim2026!"
SESIONES = [
    ("gerencia_sim", "/api/analitica/roa-matriz/"),
    ("oficial_sim", "/api/analitica/roa-matriz/"),
    ("auditor_sim", "/analitica/dashboard/"),
    ("custodio_sim", "/api/analitica/roa-matriz/"),
    ("admin_sim", "/bitacora/"),
]
ITERACIONES_POR_SESION = 6


def ejecutar_sesion(usuario: str, ruta: str) -> list[float]:
    cj = CookieJar()
    opener = build_opener(HTTPCookieProcessor(cj))

    # Obtener CSRF token del login
    html_login = opener.open(f"{BASE_URL}/login/").read().decode("utf-8")
    m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html_login)
    csrf = m.group(1) if m else ""

    datos = urlencode(
        {"csrfmiddlewaretoken": csrf, "username": usuario, "password": PASSWORD}
    ).encode("utf-8")
    req_login = Request(
        f"{BASE_URL}/login/",
        data=datos,
        headers={"Referer": f"{BASE_URL}/login/"},
    )
    opener.open(req_login).read()

    latencias = []
    for _ in range(ITERACIONES_POR_SESION):
        t0 = time.perf_counter()
        resp = opener.open(f"{BASE_URL}{ruta}")
        resp.read()
        dt = time.perf_counter() - t0
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status} para {usuario} en {ruta}")
        latencias.append(dt)
    return latencias


def main():
    todas = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futuros = [pool.submit(ejecutar_sesion, u, r) for u, r in SESIONES]
        for f in futuros:
            todas.extend(f.result())

    todas.sort()
    idx_p95 = max(0, int(len(todas) * 0.95) - 1)
    p95 = todas[idx_p95]
    prom = statistics.mean(todas)
    print(f"[RNF02/P9] Peticiones totales (5 sesiones concurrentes): {len(todas)}")
    print(f"[RNF02/P9] Promedio: {prom:.3f} s | Max: {todas[-1]:.3f} s | p95: {p95:.3f} s")
    if p95 >= 2.5:
        print("[RNF02/P9] FALLO: p95 >= 2.5 s")
        sys.exit(1)
    print("[RNF02/P9] OK: p95 < 2.5 s cumplido.")


if __name__ == "__main__":
    main()
