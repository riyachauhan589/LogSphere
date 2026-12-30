/* ==========================================================================
   Settings & Controlled Failure Simulation Console Logic
   ========================================================================== */
(function () {
  "use strict";

  function renderKvList(containerId, pairs) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = pairs.map(([k, v, cls]) => `
      <dt class="col-5 text-secondary" style="font-size:12.5px;">${NC.escapeHtml(k)}</dt>
      <dd class="col-7 mb-1 ${cls || "text-light mono"}" style="font-size:12.5px;word-break:break-word;">${NC.escapeHtml(v)}</dd>
    `).join("");
  }

  async function loadSettings() {
    const res = await NC.apiFetch("/api/settings");
    if (!res.ok || !res.data) {
      NC.showToast("Failed to load application settings.", "error");
      return;
    }

    const app = res.data.application || {};
    const rt = res.data.runtime || {};
    const log = res.data.logging || {};
    const diag = res.data.diagnostics || {};

    renderKvList("settingsAppInfo", [
      ["Application Name", app.name || "NexaCore"],
      ["Version", `v${app.version || "—"}`],
      ["Environment", String(app.environment || "—").toUpperCase()],
      ["Debug Mode", app.debug_mode ? "Enabled (Dev)" : "Disabled (Safe)"],
      ["AWS Region", app.region || "—"],
      ["Observability Stack", app.observability_stack || "—", "text-info"],
      ["Python Runtime", rt.python_version || "—"],
      ["Platform", rt.platform || "—"],
      ["SECRET_KEY Set", rt.secret_key_configured ? "Configured via env" : "Ephemeral session key"],
    ]);

    renderKvList("settingsLogInfo", [
      ["Format", "Structured JSON (single-line)"],
      ["Log Level", log.level || "INFO"],
      ["Stdout Stream", log.stdout_enabled ? "Active" : "Disabled"],
      ["Local Log File", log.file_enabled ? log.log_file_name : "Disabled"],
      ["Max Rotation Size", `${Math.round((log.max_file_bytes || 0) / (1024 * 1024))} MB`],
      ["Backup Count", String(log.backup_count ?? "—")],
      ["Secret Redaction", log.redaction_enabled ? "Enabled" : "Disabled"],
    ]);

    const badge = document.getElementById("diagTokenStatusBadge");
    if (diag.control_token_configured) {
      badge.className = "nc-badge nc-badge-live";
      badge.textContent = "DEMO_CONTROL_TOKEN Configured";
    } else {
      badge.className = "nc-badge nc-badge-warning";
      badge.textContent = "Disabled (Token Not Set)";
    }

    const maxCpu = diag.max_cpu_test_seconds || 10;
    document.getElementById("maxCpuHint").textContent = `${maxCpu}s`;
    document.getElementById("diagCpuDuration").setAttribute("max", String(maxCpu));

    const epBody = document.getElementById("settingsEndpointsBody");
    const endpoints = res.data.endpoints || [];
    epBody.innerHTML = endpoints.map((ep) => `
      <tr>
        <td>${NC.methodBadge(ep.method)}</td>
        <td class="mono text-light">${NC.escapeHtml(ep.path)}</td>
        <td>${NC.escapeHtml(ep.category)}</td>
        <td>${ep.auth === "Public"
          ? `<span class="nc-badge nc-badge-neutral">Public</span>`
          : `<span class="nc-badge nc-badge-warning mono">${NC.escapeHtml(ep.auth)}</span>`}</td>
      </tr>
    `).join("");

    NC.updateSyncTimestamp();
  }

  function showResult(status, payload) {
    const wrap = document.getElementById("diagResultWrap");
    const badge = document.getElementById("diagResultStatus");
    const box = document.getElementById("diagResultJson");
    wrap.classList.remove("d-none");
    badge.textContent = `HTTP ${status}`;
    badge.className = NC.statusBadgeClass(status);
    box.textContent = JSON.stringify(payload, null, 2);
  }

  async function invokeDiagnostic(endpoint, body, buttonEl) {
    const token = document.getElementById("diagTokenInput").value.trim();
    if (!token) {
      NC.showToast("Enter your DEMO_CONTROL_TOKEN before triggering diagnostic endpoints.", "warning", "Authorization Required");
      document.getElementById("diagTokenInput").focus();
      return;
    }

    buttonEl.disabled = true;
    try {
      const res = await NC.apiFetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Demo-Token": token,
        },
        body: JSON.stringify(body || {}),
      });
      showResult(res.status, res.data || { status: res.status });
      if (endpoint.endsWith("/error") && res.status >= 500 && res.data && res.data.simulated) {
        NC.showToast(`Simulated ${res.data.level} logged (HTTP ${res.status}). Application remains healthy.`, "warning", "Fault Simulation Recorded");
      } else if (res.ok) {
        NC.showToast(`Executed ${endpoint} successfully (HTTP ${res.status}).`, "success", "Diagnostic Completed");
      } else {
        NC.showToast((res.data && res.data.message) || `Request rejected (HTTP ${res.status}).`, "error", "Diagnostic Failed");
      }
      NC.pollGlobalShell();
    } catch (_err) {
      NC.showToast("Network error executing diagnostic request.", "error");
    } finally {
      buttonEl.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("setRefreshBtn").addEventListener("click", loadSettings);

    const warnBtn = document.getElementById("btnSimWarning");
    warnBtn.addEventListener("click", async () => {
      const message = document.getElementById("diagMessageInput").value.trim();
      const payload = message ? { message } : {};
      await invokeDiagnostic("/api/test/warning", payload, warnBtn);
    });

    const errBtn = document.getElementById("btnSimError");
    errBtn.addEventListener("click", async () => {
      const severity = document.getElementById("diagSeveritySelect").value;
      const confirmed = await NC.confirmAction({
        title: "Trigger Controlled Error Event?",
        message: `This sends POST /api/test/error with severity ${severity}. It logs a simulated failure event and returns HTTP 500 while keeping NexaCore healthy.`,
        confirmText: "Trigger Error",
        danger: true,
      });
      if (!confirmed) return;
      const message = document.getElementById("diagMessageInput").value.trim();
      const payload = { severity, status_code: 500 };
      if (message) payload.message = message;
      await invokeDiagnostic("/api/test/error", payload, errBtn);
    });

    const cpuBtn = document.getElementById("btnSimCpu");
    cpuBtn.addEventListener("click", async () => {
      const duration = Number(document.getElementById("diagCpuDuration").value || 2);
      const intensity = Number(document.getElementById("diagCpuIntensity").value || 0.5);
      const confirmed = await NC.confirmAction({
        title: "Run Bounded CPU Workload?",
        message: `Executes a bounded SHA-256 workload for ${duration}s at ${Math.round(intensity * 100)}% target duty cycle to test monitoring alarms.`,
        confirmText: "Execute Load Test",
        danger: false,
      });
      if (!confirmed) return;
      await invokeDiagnostic("/api/test/cpu-load", { duration_seconds: duration, intensity }, cpuBtn);
    });

    loadSettings();
  });
})();
