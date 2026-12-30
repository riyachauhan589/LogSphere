/* ==========================================================================
   NexaCore Core Frontend Shell & Utilities (CSP-safe, no inline handlers)
   ========================================================================== */
(function () {
  "use strict";

  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatNumber(num) {
    if (num === null || num === undefined || Number.isNaN(Number(num))) return "—";
    return Number(num).toLocaleString();
  }

  function formatMs(ms) {
    if (ms === null || ms === undefined || Number.isNaN(Number(ms))) return "—";
    const val = Number(ms);
    return val >= 1000 ? `${(val / 1000).toFixed(2)} s` : `${val.toFixed(1)} ms`;
  }

  function formatUtcTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toISOString().replace("T", " ").slice(0, 19);
  }

  function formatUtcShort(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toISOString().slice(11, 19);
  }

  function levelBadgeClass(level) {
    const lvl = String(level || "INFO").toUpperCase();
    if (lvl === "CRITICAL") return "nc-badge nc-badge-critical";
    if (lvl === "ERROR") return "nc-badge nc-badge-error";
    if (lvl === "WARNING") return "nc-badge nc-badge-warning";
    return "nc-badge nc-badge-info";
  }

  function statusBadgeClass(code) {
    const n = Number(code);
    if (n >= 500) return "nc-badge nc-badge-error mono";
    if (n >= 400) return "nc-badge nc-badge-warning mono";
    if (n >= 200 && n < 400) return "nc-badge nc-badge-live mono";
    return "nc-badge nc-badge-neutral mono";
  }

  function methodBadge(method) {
    const m = String(method || "GET").toUpperCase();
    const safe = ["GET", "POST", "PUT", "PATCH", "DELETE"].includes(m) ? m : "GET";
    return `<span class="nc-method nc-method-${safe}">${escapeHtml(m)}</span>`;
  }

  function updateSyncTimestamp() {
    const el = document.getElementById("footerLastSync");
    if (el) {
      el.textContent = new Date().toISOString().slice(11, 19) + " UTC";
    }
  }

  async function apiFetch(url, options) {
    const opts = Object.assign({ method: "GET", headers: {} }, options || {});
    opts.headers = Object.assign({ Accept: "application/json" }, opts.headers);
    if (opts.method.toUpperCase() !== "GET" && csrfToken) {
      opts.headers["X-CSRF-Token"] = csrfToken;
    }
    const resp = await fetch(url, opts);
    let data = null;
    try {
      data = await resp.json();
    } catch (_err) {
      data = null;
    }
    return { ok: resp.ok, status: resp.status, data };
  }

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  // Toast Notifications
  function showToast(message, type, title) {
    const container = document.getElementById("ncToastContainer");
    if (!container) return;
    const tone = ["success", "warning", "error", "info"].includes(type) ? type : "info";
    const toast = document.createElement("div");
    toast.className = `nc-toast ${tone}`;
    const label = title ? `<div class="fw-semibold mb-1" style="font-size:12.5px;">${escapeHtml(title)}</div>` : "";
    toast.innerHTML = `<div class="flex-grow-1">${label}<div>${escapeHtml(message)}</div></div>`;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateY(6px)";
      toast.style.transition = "all 200ms ease";
      setTimeout(() => toast.remove(), 220);
    }, 4200);
  }

  // Reusable Confirm Modal
  function confirmAction(opts) {
    const modal = document.getElementById("ncConfirmModal");
    const titleEl = document.getElementById("ncConfirmTitle");
    const bodyEl = document.getElementById("ncConfirmBody");
    const acceptBtn = document.getElementById("ncConfirmAccept");
    const cancelBtn = document.getElementById("ncConfirmCancel");
    const closeBtn = document.getElementById("ncConfirmClose");
    if (!modal || !titleEl || !bodyEl || !acceptBtn) {
      return Promise.resolve(window.confirm(opts.message || "Proceed?"));
    }

    titleEl.textContent = opts.title || "Confirm Action";
    bodyEl.textContent = opts.message || "Are you sure you want to continue?";
    acceptBtn.textContent = opts.confirmText || "Confirm";
    acceptBtn.className = opts.danger ? "nc-btn nc-btn-danger" : "nc-btn nc-btn-primary";
    modal.classList.add("open");

    return new Promise((resolve) => {
      function cleanup(result) {
        modal.classList.remove("open");
        acceptBtn.removeEventListener("click", onAccept);
        cancelBtn.removeEventListener("click", onCancel);
        closeBtn.removeEventListener("click", onCancel);
        modal.removeEventListener("click", onBackdrop);
        resolve(result);
      }
      function onAccept() { cleanup(true); }
      function onCancel() { cleanup(false); }
      function onBackdrop(e) { if (e.target === modal) cleanup(false); }

      acceptBtn.addEventListener("click", onAccept);
      cancelBtn.addEventListener("click", onCancel);
      closeBtn.addEventListener("click", onCancel);
      modal.addEventListener("click", onBackdrop);
    });
  }

  // Detail Inspection Modal
  function showDetailModal(title, obj) {
    const modal = document.getElementById("ncDetailModal");
    const titleEl = document.getElementById("ncDetailTitle");
    const bodyEl = document.getElementById("ncDetailBody");
    if (!modal || !titleEl || !bodyEl) return;
    titleEl.textContent = title || "Record Details";
    bodyEl.innerHTML = `<pre class="nc-code-box mb-0">${escapeHtml(JSON.stringify(obj, null, 2))}</pre>`;
    modal.classList.add("open");
  }

  function closeDetailModal() {
    const modal = document.getElementById("ncDetailModal");
    if (modal) modal.classList.remove("open");
  }

  function downloadJson(filename, payload) {
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // Live Global Health Pill & Notification Feed
  async function pollGlobalShell() {
    const pill = document.getElementById("globalHealthPill");
    const textEl = document.getElementById("globalHealthText");
    try {
      const res = await apiFetch("/health");
      if (pill && textEl) {
        if (res.ok && res.data && res.data.status === "healthy") {
          pill.className = "nc-status-pill healthy";
          textEl.innerHTML = `<span class="nc-status-text-long">Backend </span>Healthy`;
        } else {
          pill.className = "nc-status-pill degraded";
          textEl.innerHTML = `<span class="nc-status-text-long">Backend </span>Degraded`;
        }
      }
    } catch (_err) {
      if (pill && textEl) {
        pill.className = "nc-status-pill degraded";
        textEl.textContent = "Unreachable";
      }
    }

    try {
      const evtRes = await apiFetch("/api/events?limit=8");
      if (evtRes.ok && evtRes.data) {
        const counts = evtRes.data.level_counts || {};
        const errTotal = (counts.ERROR || 0) + (counts.CRITICAL || 0);
        const badge = document.getElementById("sidebarErrorBadge");
        if (badge) {
          badge.textContent = errTotal;
          badge.className = errTotal > 0 ? "nc-nav-badge danger" : "nc-nav-badge";
        }
        const dot = document.getElementById("notifDot");
        if (dot) {
          dot.classList.toggle("visible", errTotal > 0 || (counts.WARNING || 0) > 0);
        }
        const list = document.getElementById("notifList");
        if (list) {
          const items = evtRes.data.items || [];
          if (items.length === 0) {
            list.innerHTML = `<div class="nc-empty py-4"><div class="small">No system events recorded yet.</div></div>`;
          } else {
            list.innerHTML = items.slice(0, 6).map((item) => `
              <div class="nc-event-item" style="padding:10px 14px;">
                <div class="flex-grow-1 min-w-0">
                  <div class="d-flex align-items-center justify-content-between gap-2 mb-1">
                    <span class="${levelBadgeClass(item.level)}" style="font-size:10px;padding:1px 6px;">${escapeHtml(item.level)}</span>
                    <span class="mono text-muted" style="font-size:10.5px;">${escapeHtml(formatUtcShort(item.timestamp))}</span>
                  </div>
                  <div class="text-light text-truncate" style="font-size:12px;">${escapeHtml(item.message)}</div>
                </div>
              </div>
            `).join("");
          }
        }
      }
    } catch (_err) {
      // Ignore background shell poll error
    }
    updateSyncTimestamp();
  }

  function initShellEvents() {
    // Sidebar mobile drawer
    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("ncSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    function closeSidebar() {
      if (sidebar) sidebar.classList.remove("open");
      if (backdrop) backdrop.classList.remove("open");
    }
    if (menuBtn && sidebar && backdrop) {
      menuBtn.addEventListener("click", () => {
        sidebar.classList.toggle("open");
        backdrop.classList.toggle("open");
      });
      backdrop.addEventListener("click", closeSidebar);
    }

    // Popovers
    const notifBtn = document.getElementById("notifToggleBtn");
    const notifPanel = document.getElementById("notifPanel");
    const profileBtn = document.getElementById("profileToggleBtn");
    const profilePanel = document.getElementById("profilePanel");

    if (notifBtn && notifPanel) {
      notifBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        if (profilePanel) profilePanel.classList.remove("open");
        notifPanel.classList.toggle("open");
      });
    }
    if (profileBtn && profilePanel) {
      profileBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        if (notifPanel) notifPanel.classList.remove("open");
        profilePanel.classList.toggle("open");
      });
    }
    document.addEventListener("click", () => {
      if (notifPanel) notifPanel.classList.remove("open");
      if (profilePanel) profilePanel.classList.remove("open");
    });

    // Detail modal close bindings
    const detailModal = document.getElementById("ncDetailModal");
    const detailClose = document.getElementById("ncDetailClose");
    const detailDone = document.getElementById("ncDetailDone");
    if (detailClose) detailClose.addEventListener("click", closeDetailModal);
    if (detailDone) detailDone.addEventListener("click", closeDetailModal);
    if (detailModal) {
      detailModal.addEventListener("click", (e) => {
        if (e.target === detailModal) closeDetailModal();
      });
    }

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeDetailModal();
    });
  }

  window.NC = {
    escapeHtml,
    formatNumber,
    formatMs,
    formatUtcTime,
    formatUtcShort,
    levelBadgeClass,
    statusBadgeClass,
    methodBadge,
    apiFetch,
    refreshIcons,
    showToast,
    confirmAction,
    showDetailModal,
    downloadJson,
    updateSyncTimestamp,
    pollGlobalShell,
  };

  document.addEventListener("DOMContentLoaded", () => {
    refreshIcons();
    initShellEvents();
    pollGlobalShell();
    setInterval(pollGlobalShell, 15000);
  });
})();
