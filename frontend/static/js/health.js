/* ==========================================================================
   Service Health Page Logic (Strictly reflects actual /health & /ready probes)
   ========================================================================== */
(function () {
  "use strict";

  function componentBadge(status) {
    if (status === "healthy") return `<span class="nc-badge nc-badge-live">HEALTHY</span>`;
    if (status === "pending_integration") return `<span class="nc-badge nc-badge-pending">NOT CONNECTED</span>`;
    if (status === "degraded") return `<span class="nc-badge nc-badge-warning">DEGRADED</span>`;
    return `<span class="nc-badge nc-badge-error">UNHEALTHY</span>`;
  }

  async function runHealthProbe() {
    const banner = document.getElementById("healthBanner");
    const t0 = performance.now();

    let healthRes, readyRes, svcRes;
    try {
      [healthRes, readyRes, svcRes] = await Promise.all([
        NC.apiFetch("/health"),
        NC.apiFetch("/ready"),
        NC.apiFetch("/api/services"),
      ]);
    } catch (_err) {
      banner.className = "nc-notice danger mb-4";
      banner.innerHTML = `<i data-lucide="x-octagon"></i><div><strong>Backend Unreachable:</strong> Health probe failed to connect to NexaCore. Never report healthy when the probe fails.</div>`;
      document.getElementById("shBackendStatus").textContent = "Unreachable";
      document.getElementById("shBackendStatus").style.color = "#f87171";
      document.getElementById("shHttpBadge").className = "nc-badge nc-badge-error";
      document.getElementById("shHttpBadge").textContent = "ERROR";
      NC.refreshIcons();
      return;
    }

    const roundTripMs = performance.now() - t0;

    // Raw probe boxes
    const rawHealthCode = document.getElementById("rawHealthCode");
    const rawReadyCode = document.getElementById("rawReadyCode");
    rawHealthCode.textContent = `HTTP ${healthRes.status}`;
    rawHealthCode.className = NC.statusBadgeClass(healthRes.status);
    document.getElementById("rawHealthJson").textContent = JSON.stringify(healthRes.data || { error: "empty" }, null, 2);

    rawReadyCode.textContent = `HTTP ${readyRes.status}`;
    rawReadyCode.className = NC.statusBadgeClass(readyRes.status);
    document.getElementById("rawReadyJson").textContent = JSON.stringify(readyRes.data || { error: "empty" }, null, 2);

    const healthy = healthRes.ok && healthRes.data && healthRes.data.status === "healthy";
    const ready = readyRes.ok && readyRes.data && readyRes.data.status === "ready";

    if (healthy && ready) {
      banner.className = "nc-notice info mb-4";
      banner.style.borderColor = "rgba(16,185,129,0.35)";
      banner.style.background = "rgba(16,185,129,0.09)";
      banner.style.color = "#a7f3d0";
      banner.innerHTML = `<i data-lucide="check-circle-2"></i><div><strong>All Core Health Probes Passing:</strong> <span class="mono">/health</span> returned HTTP ${healthRes.status} (${NC.escapeHtml(healthRes.data.status)}) and <span class="mono">/ready</span> returned HTTP ${readyRes.status} (${NC.escapeHtml(readyRes.data.status)}).</div>`;
    } else {
      banner.className = "nc-notice danger mb-4";
      banner.innerHTML = `<i data-lucide="alert-octagon"></i><div><strong>Health Check Failure Detected:</strong> <span class="mono">/health</span> returned HTTP ${healthRes.status} and <span class="mono">/ready</span> returned HTTP ${readyRes.status}. Investigate service logs immediately.</div>`;
    }

    const statusEl = document.getElementById("shBackendStatus");
    statusEl.textContent = healthy ? "Healthy" : "Unhealthy";
    statusEl.style.color = healthy ? "#6ee7b7" : "#fca5a5";
    const httpBadge = document.getElementById("shHttpBadge");
    httpBadge.textContent = `HTTP ${healthRes.status}`;
    httpBadge.className = NC.statusBadgeClass(healthRes.status);

    document.getElementById("shProbeLatency").textContent = NC.formatMs(roundTripMs);
    document.getElementById("shReadyStatus").textContent = ready ? "Ready" : "Not Ready";

    if (healthRes.data) {
      document.getElementById("shUptime").textContent = healthRes.data.uptime_formatted || "—";
      document.getElementById("shLastCheck").textContent = NC.formatUtcShort(healthRes.data.timestamp);
    }

    if (svcRes.ok && svcRes.data) {
      document.getElementById("shAvailability").textContent = `${Number(svcRes.data.api_availability_pct ?? 100).toFixed(2)}%`;
      const grid = document.getElementById("servicesGrid");
      const services = svcRes.data.services || [];
      grid.innerHTML = services.map((s) => `
        <div class="col-12 col-md-6 col-xl-4">
          <div class="nc-service-card">
            <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
              <div>
                <div class="fw-semibold text-light">${NC.escapeHtml(s.name)}</div>
                <div class="small text-muted">${NC.escapeHtml(s.category)}</div>
              </div>
              ${componentBadge(s.status)}
            </div>
            <div class="small text-secondary mb-3">${NC.escapeHtml(s.details)}</div>
            <div class="d-flex justify-content-between align-items-center pt-2 border-top" style="border-color:var(--nc-border) !important;font-size:11.5px;">
              <span class="mono text-info">${NC.escapeHtml(s.endpoint)}</span>
              <span class="mono text-light">${s.response_time_ms !== null ? NC.escapeHtml(NC.formatMs(s.response_time_ms)) : "—"}</span>
            </div>
          </div>
        </div>
      `).join("");
    }

    NC.refreshIcons();
    NC.updateSyncTimestamp();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const btn = document.getElementById("healthProbeNowBtn");
    if (btn) {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        await runHealthProbe();
        btn.disabled = false;
        NC.showToast("Live health & readiness probe completed.", "success");
      });
    }
    runHealthProbe();
    setInterval(runHealthProbe, 15000);
  });
})();
