/* ==========================================================================
   NexaCore Chart.js Theme & Reusable Chart Builders
   ========================================================================== */
(function () {
  "use strict";

  const PALETTE = {
    grid: "rgba(148, 163, 184, 0.10)",
    tick: "#64748b",
    tooltipBg: "#0b1324",
    tooltipBorder: "rgba(56, 189, 248, 0.35)",
    cyan: "#22d3ee",
    cyanFill: "rgba(34, 211, 238, 0.14)",
    blue: "#3b82f6",
    blueFill: "rgba(59, 130, 246, 0.16)",
    emerald: "#10b981",
    emeraldFill: "rgba(16, 185, 129, 0.15)",
    amber: "#f59e0b",
    rose: "#ef4444",
    indigo: "#6366f1",
  };

  function configureDefaults() {
    if (!window.Chart) return;
    Chart.defaults.font.family = "'Inter', -apple-system, BlinkMacSystemFont, sans-serif";
    Chart.defaults.font.size = 11.5;
    Chart.defaults.color = PALETTE.tick;
    Chart.defaults.plugins.tooltip.backgroundColor = PALETTE.tooltipBg;
    Chart.defaults.plugins.tooltip.borderColor = PALETTE.tooltipBorder;
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
    Chart.defaults.plugins.tooltip.titleColor = "#f8fafc";
    Chart.defaults.plugins.tooltip.bodyColor = "#cbd5e1";
    Chart.defaults.plugins.legend.labels.usePointStyle = true;
    Chart.defaults.plugins.legend.labels.boxWidth = 8;
    Chart.defaults.plugins.legend.labels.color = "#94a3b8";
  }

  function baseScales(yLabel) {
    return {
      x: {
        grid: { display: false },
        ticks: { color: PALETTE.tick, maxRotation: 0 },
        border: { color: PALETTE.grid },
      },
      y: {
        beginAtZero: true,
        grid: { color: PALETTE.grid },
        ticks: { color: PALETTE.tick, precision: 0 },
        border: { display: false },
        title: yLabel ? { display: true, text: yLabel, color: PALETTE.tick, font: { size: 11 } } : { display: false },
      },
    };
  }

  function createRequestTrendChart(canvasId, series) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return null;
    const labels = series.map((p) => p.label);
    const total = series.map((p) => p.requests);
    const ok = series.map((p) => p.success);

    return new Chart(canvas, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Total Requests",
            data: total,
            borderColor: PALETTE.cyan,
            backgroundColor: PALETTE.cyanFill,
            fill: true,
            tension: 0.35,
            borderWidth: 2.2,
            pointRadius: 3,
            pointHoverRadius: 5,
            pointBackgroundColor: PALETTE.cyan,
          },
          {
            label: "Successful (2xx/3xx)",
            data: ok,
            borderColor: PALETTE.emerald,
            backgroundColor: "transparent",
            borderDash: [4, 4],
            tension: 0.35,
            borderWidth: 1.8,
            pointRadius: 2,
            pointHoverRadius: 4,
            pointBackgroundColor: PALETTE.emerald,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { position: "top", align: "end" } },
        scales: baseScales("Requests"),
      },
    });
  }

  function createErrorTrendChart(canvasId, series) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return null;
    return new Chart(canvas, {
      type: "bar",
      data: {
        labels: series.map((p) => p.label),
        datasets: [
          {
            label: "4xx Client",
            data: series.map((p) => p.errors_4xx),
            backgroundColor: "rgba(245, 158, 11, 0.78)",
            borderRadius: 5,
            maxBarThickness: 18,
          },
          {
            label: "5xx Server",
            data: series.map((p) => p.errors_5xx),
            backgroundColor: "rgba(239, 68, 68, 0.85)",
            borderRadius: 5,
            maxBarThickness: 18,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: { legend: { position: "top", align: "end" } },
        scales: {
          x: { stacked: true, grid: { display: false }, ticks: { color: PALETTE.tick }, border: { color: PALETTE.grid } },
          y: { stacked: true, beginAtZero: true, grid: { color: PALETTE.grid }, ticks: { color: PALETTE.tick, precision: 0 }, border: { display: false } },
        },
      },
    });
  }

  function createLatencyChart(canvasId, series) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return null;
    return new Chart(canvas, {
      type: "line",
      data: {
        labels: series.map((p) => p.label),
        datasets: [
          {
            label: "Avg Response Time (ms)",
            data: series.map((p) => p.avg_latency_ms),
            borderColor: PALETTE.indigo,
            backgroundColor: "rgba(99, 102, 241, 0.16)",
            fill: true,
            tension: 0.35,
            borderWidth: 2.2,
            pointRadius: 3,
            pointBackgroundColor: PALETTE.indigo,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "top", align: "end" } },
        scales: baseScales("ms"),
      },
    });
  }

  function createStatusDoughnut(canvasId, dist) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) return null;
    const values = [dist["2xx"] || 0, dist["3xx"] || 0, dist["4xx"] || 0, dist["5xx"] || 0];
    const hasData = values.some((v) => v > 0);
    return new Chart(canvas, {
      type: "doughnut",
      data: {
        labels: hasData ? ["2xx Success", "3xx Redirect", "4xx Client", "5xx Server"] : ["No traffic"],
        datasets: [
          {
            data: hasData ? values : [1],
            backgroundColor: hasData
              ? [PALETTE.emerald, PALETTE.cyan, PALETTE.amber, PALETTE.rose]
              : ["rgba(148, 163, 184, 0.18)"],
            borderColor: "#0f182a",
            borderWidth: 3,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: { position: "bottom", labels: { padding: 12 } },
        },
      },
    });
  }

  configureDefaults();

  window.NCCharts = {
    createRequestTrendChart,
    createErrorTrendChart,
    createLatencyChart,
    createStatusDoughnut,
  };
})();
