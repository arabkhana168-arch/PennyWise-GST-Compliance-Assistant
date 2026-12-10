/* PennyWise API Client & Shared Formatters */

const Api = {
  async request(url, options = {}) {
    const isFormData = options.body instanceof FormData;
    const headers = isFormData ? {} : { "Content-Type": "application/json", ...(options.headers || {}) };
    const resp = await fetch(url, { ...options, headers });
    let data = null;
    try {
      data = await resp.json();
    } catch (_) {
      data = { ok: false, error: `HTTP ${resp.status} ${resp.statusText}` };
    }
    if (!resp.ok || data.ok === false) {
      const err = new Error(data.error || `Request failed (${resp.status})`);
      err.payload = data;
      err.status = resp.status;
      throw err;
    }
    return data;
  },

  get(url) {
    return this.request(url, { method: "GET" });
  },

  post(url, body) {
    return this.request(url, { method: "POST", body: JSON.stringify(body || {}) });
  },

  upload(url, formData) {
    return this.request(url, { method: "POST", body: formData });
  },
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatINR(amount) {
  const num = Number(amount || 0);
  return "₹" + num.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

function statusBadge(status) {
  const s = String(status || "");
  const lower = s.toLowerCase();
  let cls = "badge-neutral";
  if (lower.includes("matched") && !lower.includes("fuzzy") && !lower.includes("mismatch")) cls = "badge-good";
  else if (lower === "valid" || lower === "low" || lower === "success" || lower === "compliant" || lower.includes("delivered") || lower.includes("approved")) cls = "badge-good";
  else if (lower.includes("fuzzy") || lower.includes("review")) cls = "badge-info";
  else if (lower.includes("mismatch") || lower.includes("duplicate") || lower.includes("expiring") || lower === "medium" || lower.includes("verification") || lower.includes("simulated")) cls = "badge-warning";
  else if (lower.includes("missing") || lower.includes("expired") || lower === "high" || lower === "error" || lower === "blocked" || lower.includes("rejected")) cls = "badge-critical";
  return `<span class="badge ${cls}">${escapeHtml(s)}</span>`;
}

function showToast(message, type = "success") {
  const stack = document.getElementById("toast-container");
  if (!stack) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    setTimeout(() => el.remove(), 220);
  }, 3600);
}
