/* ==========================================================================
   System Logs Structured Event Viewer Logic
   ========================================================================== */
(function () {
  "use strict";

  let currentEvents = [];
  let autoRefresh = true;
  let timerId = null;
  let searchTimer = null;

  function syncModules(modules) {
    const select = document.getElementById("logModuleSelect");
    const current = select.value;
    const opts = [`<option value="all">All Modules</option>`]
      .concat((modules || []).map((m) => `<option value="${NC.escapeHtml(m)}">${NC.escapeHtml(m)}</option>`));
    select.innerHTML = opts.join("");
    if ([...select.options].some((o) => o.value === current)) {
      select.value = current;
    }
  }

  async function loadLogs() {
    const search = document.getElementById("logSearchInput").value.trim();
    const level = document.getElementById("logLevelSelect").value;
    const module = document.getElementById("logModuleSelect").value;

    const params = new URLSearchParams({ limit: "250" });
    if (search) params.set("search", search);
    if (level && level !== "ALL") params.set("level", level);
    if (module && module !== "all") params.set("module", module);

    const tbody = document.getElementById("logTableBody");
    const res = await NC.apiFetch(`/api/events?${params.toString()}`);

    if (!res.ok || !res.data) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center py-5 text-danger">Unable to retrieve structured log events.</td></tr>`;
      return;
    }

    const counts = res.data.level_counts || {};
    document.getElementById("logCountInfo").textContent = NC.formatNumber(counts.INFO || 0);
    document.getElementById("logCountWarning").textContent = NC.formatNumber(counts.WARNING || 0);
    document.getElementById("logCountError").textContent = NC.formatNumber(counts.ERROR || 0);
    document.getElementById("logCountCritical").textContent = NC.formatNumber(counts.CRITICAL || 0);

    syncModules(res.data.modules || []);
    currentEvents = res.data.items || [];
    document.getElementById("logShownCount").textContent = NC.formatNumber(currentEvents.length);

    if (currentEvents.length === 0) {
      tbody.innerHTML = `
        <tr><td colspan="5">
          <div class="nc-empty">
            <div class="nc-empty-icon"><i data-lucide="file-search"></i></div>
            <div class="nc-empty-title">No Events Match Filter</div>
            <div class="small">Try broadening your search or selecting All Levels.</div>
          </div>
        </td></tr>`;
      NC.refreshIcons();
      return;
    }

    tbody.innerHTML = currentEvents.map((evt, idx) => `
      <tr class="clickable" data-idx="${idx}">
        <td class="mono text-secondary" style="font-size:12px;white-space:nowrap;">${NC.escapeHtml(NC.formatUtcTime(evt.timestamp))}</td>
        <td><span class="${NC.levelBadgeClass(evt.level)}">${NC.escapeHtml(evt.level)}</span></td>
        <td class="mono text-info" style="font-size:12px;">${NC.escapeHtml(evt.event || "log")}</td>
        <td class="text-light">${NC.escapeHtml(evt.message)}</td>
        <td class="mono text-muted" style="font-size:11.5px;">${NC.escapeHtml(evt.module || "nexacore")}</td>
      </tr>
    `).join("");

    tbody.querySelectorAll("tr[data-idx]").forEach((row) => {
      row.addEventListener("click", () => {
        const record = currentEvents[Number(row.getAttribute("data-idx"))];
        if (record) NC.showDetailModal(`Log Event · ${record.level} (${record.event || "event"})`, record);
      });
    });

    NC.updateSyncTimestamp();
  }

  function startAutoTimer() {
    clearInterval(timerId);
    if (autoRefresh) {
      timerId = setInterval(loadLogs, 6000);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("logSearchInput").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadLogs, 250);
    });
    document.getElementById("logLevelSelect").addEventListener("change", loadLogs);
    document.getElementById("logModuleSelect").addEventListener("change", loadLogs);
    document.getElementById("logResetBtn").addEventListener("click", () => {
      document.getElementById("logSearchInput").value = "";
      document.getElementById("logLevelSelect").value = "ALL";
      document.getElementById("logModuleSelect").value = "all";
      loadLogs();
    });
    document.getElementById("logRefreshBtn").addEventListener("click", loadLogs);
    document.getElementById("logExportBtn").addEventListener("click", () => {
      NC.downloadJson("nexacore-system-logs.json", currentEvents);
      NC.showToast("Exported sanitized JSON log events.", "success");
    });

    document.querySelectorAll("[data-quick-level]").forEach((card) => {
      card.addEventListener("click", () => {
        document.getElementById("logLevelSelect").value = card.getAttribute("data-quick-level");
        loadLogs();
      });
    });

    const autoBtn = document.getElementById("logAutoToggleBtn");
    autoBtn.addEventListener("click", () => {
      autoRefresh = !autoRefresh;
      autoBtn.innerHTML = autoRefresh
        ? `<i data-lucide="pause"></i><span>Auto-Refresh: ON</span>`
        : `<i data-lucide="play"></i><span>Auto-Refresh: OFF</span>`;
      NC.refreshIcons();
      startAutoTimer();
    });

    loadLogs();
    startAutoTimer();
  });
})();
