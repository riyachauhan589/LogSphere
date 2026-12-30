/* ==========================================================================
   System Performance Analytics Page Logic
   ========================================================================== */
(function () {
  "use strict";

  let reqChart = null;
  let latChart = null;
  let statusChart = null;
  let mode = "live";
  let lastPerf = null;

  function renderCharts(data) {
    const ts = data.time_series || {};
    const active = mode === "sample" ? (ts.sample_demonstration || []) : (ts.live || []);

    const reqBadge = document.getElementById("perfReqBadge");
    const latBadge = document.getElementById("perfLatBadge");
    const badgeClass = mode === "sample" ? "nc-badge nc-badge-sample" : "nc-badge nc-badge-live";
    const badgeLabel = mode === "sample" ? "SAMPLE" : "LIVE";
    reqBadge.className = badgeClass; reqBadge.textContent = badgeLabel;
    latBadge.className = badgeClass; latBadge.textContent = badgeLabel;

    if (reqChart) reqChart.destroy();
    if (latChart) latChart.destroy();
    if (statusChart) statusChart.destroy();

    reqChart = NCCharts.createRequestTrendChart("perfRequestsChart", active);
    latChart = NCCharts.createLatencyChart("perfLatencyChart", active);
    statusChart = NCCharts.createStatusDoughnut("perfStatusChart", data.status_distribution || {});
  }

  async function loadPerformance() {
    const res = await NC.apiFetch("/api/performance");
    if (!res.ok || !res.data) {
      NC.showToast("Failed to load performance telemetry.", "error");
      return;
    }

    lastPerf = res.data;
    const m = res.data.application_metrics || {};

    document.getElementById("perfTotalReq").textContent = NC.formatNumber(m.total_requests);
    document.getElementById("perfRpm").textContent = Number(m.requests_per_minute ?? 0).toFixed(1);
    document.getElementById("perfAvgMs").textContent = NC.formatMs(m.avg_response_time_ms);
    document.getElementById("perfP95Ms").textContent = NC.formatMs(m.p95_response_time_ms);
    document.getElementById("perfP99Ms").textContent = NC.formatMs(m.p99_response_time_ms);
    document.getElementById("perfErrorRate").textContent = `${Number(m.error_rate_pct ?? 0).toFixed(2)}%`;
    document.getElementById("perfFailedCount").textContent = NC.formatNumber(m.failed_requests);
    document.getElementById("perfUptime").textContent = m.uptime_formatted || "—";
    document.getElementById("perfSampleWindow").textContent = NC.formatNumber(m.sample_window_size || 0);

    const infraNote = document.getElementById("infraNoteText");
    if (infraNote && res.data.infrastructure_metrics && res.data.infrastructure_metrics.note) {
      infraNote.textContent = res.data.infrastructure_metrics.note;
    }

    const epBody = document.getElementById("perfEndpointsBody");
    const endpoints = res.data.top_endpoints || [];
    if (endpoints.length === 0) {
      epBody.innerHTML = `<tr><td colspan="6" class="text-center py-4 text-secondary">No endpoint data recorded yet.</td></tr>`;
    } else {
      epBody.innerHTML = endpoints.map((ep) => `
        <tr>
          <td>${NC.methodBadge(ep.method)}</td>
          <td class="mono text-light">${NC.escapeHtml(ep.path)}</td>
          <td class="mono">${NC.formatNumber(ep.requests)}</td>
          <td class="mono ${ep.errors > 0 ? "text-danger" : "text-muted"}">${NC.formatNumber(ep.errors)}</td>
          <td class="mono">${Number(ep.error_rate_pct).toFixed(1)}%</td>
          <td class="mono text-info">${NC.escapeHtml(NC.formatMs(ep.avg_response_time_ms))}</td>
        </tr>
      `).join("");
    }

    renderCharts(res.data);
    NC.updateSyncTimestamp();
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-perf-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-perf-mode]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        mode = btn.getAttribute("data-perf-mode") || "live";
        if (lastPerf) renderCharts(lastPerf);
      });
    });
    document.getElementById("perfRefreshBtn").addEventListener("click", loadPerformance);

    loadPerformance();
    setInterval(loadPerformance, 15000);
  });
})();
