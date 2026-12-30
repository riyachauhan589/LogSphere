/* ==========================================================================
   Overview Dashboard Page Logic
   ========================================================================== */
(function () {
  "use strict";

  let reqChart = null;
  let errChart = null;
  let seriesMode = "live";
  let lastOverview = null;

  function renderCharts(data) {
    const ts = data.time_series || {};
    const activeSeries = seriesMode === "sample" ? (ts.sample_demonstration || []) : (ts.live || []);

    const reqBadge = document.getElementById("reqChartSourceBadge");
    const errBadge = document.getElementById("errChartSourceBadge");
    const reqSubtitle = document.getElementById("reqChartSubtitle");

    if (seriesMode === "sample") {
      if (reqBadge) { reqBadge.className = "nc-badge nc-badge-sample"; reqBadge.textContent = "SAMPLE BASELINE"; }
      if (errBadge) { errBadge.className = "nc-badge nc-badge-sample"; errBadge.textContent = "SAMPLE"; }
      if (reqSubtitle) reqSubtitle.textContent = "Synthetic 12-hour demonstration dataset (not real CloudWatch traffic).";
    } else {
      if (reqBadge) { reqBadge.className = "nc-badge nc-badge-live"; reqBadge.textContent = "LIVE BACKEND"; }
      if (errBadge) { errBadge.className = "nc-badge nc-badge-live"; errBadge.textContent = "LIVE"; }
      if (reqSubtitle) reqSubtitle.textContent = "Actual per-minute HTTP request telemetry recorded by Flask.";
    }

    if (reqChart) reqChart.destroy();
    if (errChart) errChart.destroy();
    reqChart = NCCharts.createRequestTrendChart("requestTrendsChart", activeSeries);
    errChart = NCCharts.createErrorTrendChart("errorTrendsChart", activeSeries);
  }

  function renderOverview(data) {
    lastOverview = data;
    const m = data.metrics || {};
    const logs = data.log_summary || {};

    const statusEl = document.getElementById("kpiAppStatus");
    const statusCard = document.getElementById("kpiStatusCard");
    if (statusEl) {
      statusEl.textContent = data.status || "Unknown";
      statusEl.style.color = data.health_state === "healthy" ? "#6ee7b7" : "#fca5a5";
    }
    if (statusCard) {
      statusCard.className = data.health_state === "healthy" ? "nc-kpi accent-emerald" : "nc-kpi accent-rose";
    }

    document.getElementById("kpiUptime").textContent = data.uptime_formatted || "—";
    document.getElementById("kpiTotalRequests").textContent = NC.formatNumber(m.total_requests);
    document.getElementById("kpiAvailability").textContent = `${Number(m.availability_pct ?? 100).toFixed(2)}%`;
    document.getElementById("kpiSuccessRequests").textContent = NC.formatNumber(m.successful_requests);
    document.getElementById("kpiAvgLatency").textContent = NC.formatMs(m.avg_response_time_ms);
    document.getElementById("kpiFailedRequests").textContent = NC.formatNumber(m.failed_requests);
    document.getElementById("kpiErrorRate").textContent = `${Number(m.error_rate_pct ?? 0).toFixed(2)}%`;

    document.getElementById("statLogInfo").textContent = NC.formatNumber(logs.INFO || 0);
    document.getElementById("statLogWarn").textContent = NC.formatNumber(logs.WARNING || 0);
    document.getElementById("statLogError").textContent = NC.formatNumber((logs.ERROR || 0) + (logs.CRITICAL || 0));
    document.getElementById("statSimRuns").textContent = NC.formatNumber(
      (m.simulated_errors || 0) + (m.warning_events_triggered || 0) + (m.cpu_tests_executed || 0)
    );

    renderCharts(data);

    // Recent Activity table
    const actBody = document.getElementById("dashActivityBody");
    const recentAct = data.recent_activity || [];
    if (actBody) {
      if (recentAct.length === 0) {
        actBody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-secondary">No API activity captured yet.</td></tr>`;
      } else {
        actBody.innerHTML = recentAct.map((item) => `
          <tr>
            <td>${NC.methodBadge(item.method)}</td>
            <td class="mono text-light">${NC.escapeHtml(item.path)}</td>
            <td><span class="${NC.statusBadgeClass(item.status_code)}">${NC.escapeHtml(item.status_code)}</span></td>
            <td class="mono">${NC.escapeHtml(NC.formatMs(item.response_time_ms))}</td>
            <td class="mono text-muted" style="font-size:12px;">${NC.escapeHtml(NC.formatUtcShort(item.timestamp))}</td>
          </tr>
        `).join("");
      }
    }

    // Recent System Events feed
    const evtFeed = document.getElementById("dashEventsFeed");
    const recentEvents = data.recent_events || [];
    if (evtFeed) {
      if (recentEvents.length === 0) {
        evtFeed.innerHTML = `<div class="nc-empty py-4"><div class="small">No structured events buffered yet.</div></div>`;
      } else {
        evtFeed.innerHTML = recentEvents.slice(0, 6).map((evt) => `
          <div class="nc-event-item">
            <div class="flex-grow-1 min-w-0">
              <div class="d-flex align-items-center justify-content-between gap-2 mb-1">
                <span class="${NC.levelBadgeClass(evt.level)}">${NC.escapeHtml(evt.level)}</span>
                <span class="mono text-muted" style="font-size:11px;">${NC.escapeHtml(NC.formatUtcShort(evt.timestamp))}</span>
              </div>
              <div class="text-light" style="font-size:13px;">${NC.escapeHtml(evt.message)}</div>
              <div class="mono text-muted mt-1" style="font-size:11px;">${NC.escapeHtml(evt.event || "log")} · ${NC.escapeHtml(evt.module || "nexacore")}</div>
            </div>
          </div>
        `).join("");
      }
    }

    NC.updateSyncTimestamp();
  }

  async function loadOverview() {
    const res = await NC.apiFetch("/api/overview");
    if (res.ok && res.data) {
      renderOverview(res.data);
    } else {
      NC.showToast("Failed to retrieve overview telemetry from backend.", "error", "Telemetry Error");
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const refreshBtn = document.getElementById("dashRefreshBtn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", async () => {
        refreshBtn.disabled = true;
        await loadOverview();
        refreshBtn.disabled = false;
        NC.showToast("Dashboard telemetry refreshed.", "success");
      });
    }

    document.querySelectorAll("[data-series-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-series-mode]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        seriesMode = btn.getAttribute("data-series-mode") || "live";
        if (lastOverview) renderCharts(lastOverview);
      });
    });

    loadOverview();
    setInterval(loadOverview, 15000);
  });
})();
