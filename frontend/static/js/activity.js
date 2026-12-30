/* ==========================================================================
   API Activity Page Logic
   ========================================================================== */
(function () {
  "use strict";

  let currentItems = [];
  let searchTimer = null;

  async function loadActivity() {
    const search = document.getElementById("actSearchInput").value.trim();
    const outcome = document.getElementById("actOutcomeSelect").value;
    const method = document.getElementById("actMethodSelect").value;
    const sinceMinutes = document.getElementById("actTimeSelect").value;

    const params = new URLSearchParams({ limit: "200" });
    if (search) params.set("search", search);
    if (outcome) params.set("outcome", outcome);
    if (method) params.set("method", method);
    if (sinceMinutes) params.set("since_minutes", sinceMinutes);

    const tbody = document.getElementById("actTableBody");
    const res = await NC.apiFetch(`/api/activity?${params.toString()}`);

    if (!res.ok || !res.data) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center py-5 text-danger">Failed to load API activity from backend.</td></tr>`;
      return;
    }

    currentItems = res.data.items || [];
    document.getElementById("actShownCount").textContent = NC.formatNumber(currentItems.length);
    document.getElementById("actBufferBadge").textContent = `${NC.formatNumber(res.data.total_buffered)} buffered`;

    if (currentItems.length === 0) {
      tbody.innerHTML = `
        <tr><td colspan="7">
          <div class="nc-empty">
            <div class="nc-empty-icon"><i data-lucide="search-x"></i></div>
            <div class="nc-empty-title">No Matching Requests</div>
            <div class="small">Adjust your filters or generate traffic to populate live activity.</div>
          </div>
        </td></tr>`;
      NC.refreshIcons();
      return;
    }

    tbody.innerHTML = currentItems.map((item, idx) => `
      <tr class="clickable" data-idx="${idx}">
        <td>${NC.methodBadge(item.method)}</td>
        <td class="mono text-light">${NC.escapeHtml(item.path)}</td>
        <td><span class="${NC.statusBadgeClass(item.status_code)}">${NC.escapeHtml(item.status_code)}</span></td>
        <td>${item.outcome === "success"
          ? `<span class="nc-badge nc-badge-live">Success</span>`
          : `<span class="nc-badge nc-badge-error">Failure</span>`}</td>
        <td class="mono">${NC.escapeHtml(NC.formatMs(item.response_time_ms))}</td>
        <td class="mono text-muted" style="font-size:11.5px;">${NC.escapeHtml(String(item.request_id || "").slice(0, 18))}…</td>
        <td class="mono text-secondary" style="font-size:12px;">${NC.escapeHtml(NC.formatUtcTime(item.timestamp))}</td>
      </tr>
    `).join("");

    tbody.querySelectorAll("tr[data-idx]").forEach((row) => {
      row.addEventListener("click", () => {
        const record = currentItems[Number(row.getAttribute("data-idx"))];
        if (record) NC.showDetailModal(`API Request · ${record.method} ${record.path}`, record);
      });
    });

    NC.updateSyncTimestamp();
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("actSearchInput").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadActivity, 260);
    });
    ["actOutcomeSelect", "actMethodSelect", "actTimeSelect"].forEach((id) => {
      document.getElementById(id).addEventListener("change", loadActivity);
    });
    document.getElementById("actClearFiltersBtn").addEventListener("click", () => {
      document.getElementById("actSearchInput").value = "";
      document.getElementById("actOutcomeSelect").value = "all";
      document.getElementById("actMethodSelect").value = "ALL";
      document.getElementById("actTimeSelect").value = "";
      loadActivity();
    });
    document.getElementById("actRefreshBtn").addEventListener("click", loadActivity);
    document.getElementById("actExportBtn").addEventListener("click", () => {
      NC.downloadJson("nexacore-api-activity.json", currentItems);
      NC.showToast("Exported API activity JSON.", "success");
    });

    loadActivity();
    setInterval(loadActivity, 12000);
  });
})();
