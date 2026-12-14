// Actualización asíncrona con fetch() para Matriz 5x5, Indicadores IND01-IND11 y Ranking ROA (Chart.js)
(function () {
    let chartMatriz = null;
    let chartZonas = null;
    let chartControles = null;

    function colorPorZona(zona) {
        if (zona === "Crítico") return "rgba(220, 53, 69, 0.85)";
        if (zona === "Alto") return "rgba(253, 126, 20, 0.85)";
        if (zona === "Medio") return "rgba(255, 193, 7, 0.85)";
        return "rgba(25, 135, 84, 0.85)";
    }

    function badgePorZona(zona) {
        if (zona === "Crítico") return "badge bg-danger";
        if (zona === "Alto") return "badge badge-zona-alto";
        if (zona === "Medio") return "badge badge-zona-medio";
        if (zona === "Bajo") return "badge bg-success";
        return "badge bg-secondary";
    }

    function construirQueryParams() {
        const params = new URLSearchParams();
        ["area", "categoria", "dominio", "trimestre"].forEach((campo) => {
            const el = document.getElementById("filtro_" + campo);
            if (el && el.value) params.set(campo, el.value);
        });
        return params.toString();
    }

    function actualizarEnlaceCSV(qs) {
        const btnCsv = document.getElementById("btnExportarCsv");
        if (!btnCsv) return;
        const base = btnCsv.getAttribute("data-base-url");
        btnCsv.href = qs ? `${base}?${qs}` : base;
    }

    function renderMatriz5x5(matriz) {
        const ctx = document.getElementById("chartMatriz5x5");
        if (!ctx) return;

        const puntos = matriz.puntos_chart || [];
        const data = {
            datasets: [
                {
                    label: "Escenarios activos (P × I)",
                    data: puntos,
                    backgroundColor: puntos.map((p) => colorPorZona(p.zona)),
                    borderColor: "#212529",
                    borderWidth: 1,
                },
            ],
        };

        const config = {
            type: "bubble",
            data: data,
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: {
                        min: 0.5,
                        max: 5.5,
                        ticks: { stepSize: 1 },
                        title: { display: true, text: "Impacto (1..5)" },
                    },
                    y: {
                        min: 0.5,
                        max: 5.5,
                        ticks: { stepSize: 1 },
                        title: { display: true, text: "Probabilidad (1..5)" },
                    },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctxItem) => {
                                const p = ctxItem.raw;
                                return `P=${p.y} × I=${p.x} (R=${p.puntaje}, ${p.zona}): ${p.conteo} escenario(s) [${p.escenarios.join(", ")}]`;
                            },
                        },
                    },
                },
            },
        };

        if (chartMatriz) {
            chartMatriz.data = data;
            chartMatriz.update();
        } else {
            chartMatriz = new Chart(ctx, config);
        }
    }

    function renderZonas(ind01) {
        const ctx = document.getElementById("chartInd01");
        if (!ctx) return;
        const valores = [ind01.Critico, ind01.Alto, ind01.Medio, ind01.Bajo, ind01.Sin_evaluar];
        if (chartZonas) {
            chartZonas.data.datasets[0].data = valores;
            chartZonas.update();
        } else {
            chartZonas = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: ["Crítico", "Alto", "Medio", "Bajo", "Sin evaluar"],
                    datasets: [
                        {
                            label: "Escenarios",
                            data: valores,
                            backgroundColor: ["#dc3545", "#fd7e14", "#ffc107", "#198754", "#6c757d"],
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
                },
            });
        }
    }

    function renderControles(ind04) {
        const ctx = document.getElementById("chartInd04");
        if (!ctx) return;
        const valores = [
            ind04.PROPUESTO || 0,
            ind04.EN_IMPLEMENTACION || 0,
            ind04.IMPLEMENTADO || 0,
            ind04.VERIFICADO || 0,
        ];
        if (chartControles) {
            chartControles.data.datasets[0].data = valores;
            chartControles.update();
        } else {
            chartControles = new Chart(ctx, {
                type: "doughnut",
                data: {
                    labels: ["Propuesto", "En implementación", "Implementado", "Verificado"],
                    datasets: [
                        {
                            data: valores,
                            backgroundColor: ["#6c757d", "#0dcaf0", "#0d6efd", "#198754"],
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                },
            });
        }
    }

    function renderKPIs(ind, timestamp) {
        const setTxt = (id, val) => {
            const el = document.getElementById(id);
            if (el) el.textContent = val;
        };
        setTxt("kpi_timestamp", timestamp);
        setTxt("kpi_ind02", ind.IND02);
        setTxt("kpi_ind03", ind.IND03);
        setTxt("kpi_ind05", ind.IND05);
        setTxt("kpi_ind06", `M:${ind.IND06.MAYOR} | m:${ind.IND06.MENOR} | O:${ind.IND06.OBSERVACION}`);
        setTxt("kpi_ind07", `${ind.IND07.pendientes} pend. (${ind.IND07.vencidas} venc. · ${ind.IND07.pct_vencidas_texto})`);
        setTxt("kpi_ind08", ind.IND08_texto);
        setTxt("kpi_ind09", ind.IND09_texto);
        setTxt("kpi_ind10", ind.IND10_texto);
        setTxt("kpi_ind11", `${ind.IND11.total} (${ind.IND11.bloqueados_403} bloq. 403)`);
    }

    function renderAlertas(alertas) {
        const cont = document.getElementById("contenedorAlertas");
        if (!cont) return;
        if (!alertas.length) {
            cont.innerHTML = '<div class="alert alert-success py-2 mb-0">Sin alertas críticas activas para los filtros seleccionados.</div>';
            return;
        }
        cont.innerHTML = alertas
            .map(
                (a) =>
                    `<div class="alert alert-${a.nivel} py-2 mb-2"><strong>[${a.codigo}]</strong> ${a.mensaje}</div>`
            )
            .join("");
    }

    function renderRankingROA(ranking) {
        const tbody = document.getElementById("tbodyRankingRoa");
        if (!tbody) return;
        if (!ranking.length) {
            tbody.innerHTML = '<tr><td colspan="12" class="text-center text-muted">No aplicable (sin casos en el periodo).</td></tr>';
            return;
        }
        tbody.innerHTML = ranking
            .map(
                (r) => `
            <tr>
                <td class="fw-bold text-center">${r.posicion}</td>
                <td><code>${r.codigo_sim}</code></td>
                <td>${r.nombre_escenario}</td>
                <td>${r.activo_nombre} <small class="text-muted">(${r.area})</small></td>
                <td class="text-center">${r.r_inh ?? "—"}</td>
                <td class="text-center">${r.r_res !== null ? r.r_res : '<span class="text-warning small">Sin reevaluación residual</span>'}</td>
                <td class="text-center">${r.rr_pct !== null ? r.rr_pct.toFixed(1) + "%" : "—"}</td>
                <td class="text-center fw-bold">${r.c1_r_vig ?? "—"}</td>
                <td class="text-center">${r.c2_v_activo}</td>
                <td class="text-center">${r.c3_s_hall}</td>
                <td class="text-center">${r.c4_n_venc}</td>
                <td class="text-center">${r.c5_d_antig}d</td>
                <td class="text-center"><span class="${badgePorZona(r.zona)}">${r.zona}</span></td>
            </tr>`
            )
            .join("");
    }

    async function cargarAnaliticaAsync() {
        const qs = construirQueryParams();
        actualizarEnlaceCSV(qs);
        const url = qs ? `/api/analitica/roa-matriz/?${qs}` : "/api/analitica/roa-matriz/";
        const resp = await fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } });
        if (!resp.ok) return;
        const data = await resp.json();
        renderKPIs(data.indicadores, data.timestamp_corte);
        renderAlertas(data.alertas);
        renderMatriz5x5(data.matriz_5x5);
        renderZonas(data.indicadores.IND01);
        renderControles(data.indicadores.IND04);
        renderRankingROA(data.ranking_roa);
    }

    document.addEventListener("DOMContentLoaded", function () {
        ["area", "categoria", "dominio", "trimestre"].forEach((campo) => {
            document.getElementById("filtro_" + campo)?.addEventListener("change", cargarAnaliticaAsync);
        });
        document.getElementById("btnRefrescarVivo")?.addEventListener("click", cargarAnaliticaAsync);
        cargarAnaliticaAsync();
    });
})();
