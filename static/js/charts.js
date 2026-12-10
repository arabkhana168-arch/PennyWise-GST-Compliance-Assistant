/* Crisp Animated SVG Financial Visualizations for PennyWise */

const Charts = {
  renderItcExposureBySupplier(container, suppliers) {
    if (!container) return;
    const exposed = (suppliers || []).filter((s) => s.potential_itc_exposure > 0);
    if (!exposed.length) {
      container.innerHTML = `<div class="alert alert-good">No supplier ITC exposure detected in the active dataset.</div>`;
      return;
    }
    const maxVal = Math.max(...exposed.map((s) => s.potential_itc_exposure), 1);
    const rows = exposed.slice(0, 6).map((s) => {
      const pct = Math.max(4, Math.round((s.potential_itc_exposure / maxVal) * 100));
      const color = s.risk_level === "High" ? "var(--pw-red-600)" : "var(--pw-amber-600)";
      return `
        <div style="margin-bottom:12px;cursor:pointer" onclick="PennyWise.openSupplierDetail('${escapeHtml(s.supplier_gstin)}')" title="Click to inspect ${escapeHtml(s.supplier_name)}">
          <div style="display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:5px;gap:8px;">
            <span style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(s.supplier_name)}</span>
            <span class="tabular-nums" style="font-weight:700;color:${color}">${formatINR(s.potential_itc_exposure)}</span>
          </div>
          <div style="height:9px;background:var(--pw-surface-muted);border-radius:999px;overflow:hidden;">
            <div style="width:${pct}%;height:100%;background:${color};border-radius:999px;transition:width 500ms cubic-bezier(0.22,1,0.36,1);"></div>
          </div>
        </div>`;
    }).join("");
    container.innerHTML = rows;
  },

  renderReconOverview(container, summary) {
    if (!container) return;
    const segments = [
      { label: "Exact Matched", value: summary.exact_matches || 0, color: "#059669" },
      { label: "Fuzzy (Typo)", value: summary.fuzzy_matches || 0, color: "#2563EB" },
      { label: "Value Mismatch", value: summary.value_mismatches || 0, color: "#D97706" },
      { label: "Duplicate", value: summary.duplicate_invoices || 0, color: "#EA580C" },
      { label: "Missing in 2B", value: summary.missing_invoices || 0, color: "#DC2626" },
    ];
    const total = segments.reduce((acc, s) => acc + s.value, 0) || 1;
    const r = 52;
    const c = 2 * Math.PI * r;
    let offset = 0;

    const circles = segments.filter((s) => s.value > 0).map((s) => {
      const len = (s.value / total) * c;
      const dash = `${len} ${c - len}`;
      const el = `<circle cx="70" cy="70" r="${r}" fill="none" stroke="${s.color}" stroke-width="18" stroke-dasharray="${dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 70 70)"/>`;
      offset += len;
      return el;
    }).join("");

    const legend = segments.map((s) => `
      <div style="display:flex;align-items:center;justify-content:space-between;font-size:12.5px;padding:4px 0;">
        <span style="display:flex;align-items:center;gap:8px;">
          <span style="width:10px;height:10px;border-radius:3px;background:${s.color};display:inline-block;"></span>
          <span>${escapeHtml(s.label)}</span>
        </span>
        <strong class="tabular-nums">${s.value}</strong>
      </div>`).join("");

    container.innerHTML = `
      <div style="display:flex;align-items:center;gap:22px;flex-wrap:wrap;">
        <svg width="140" height="140" viewBox="0 0 140 140" aria-label="Invoice Reconciliation Donut Chart">
          <circle cx="70" cy="70" r="${r}" fill="none" stroke="var(--pw-surface-muted)" stroke-width="18"/>
          ${circles}
          <text x="70" y="66" text-anchor="middle" font-size="20" font-weight="700" fill="var(--pw-text)">${summary.total_records || 0}</text>
          <text x="70" y="83" text-anchor="middle" font-size="10.5" fill="var(--pw-text-muted)">Invoices</text>
        </svg>
        <div style="flex:1;min-width:160px;">${legend}</div>
      </div>`;
  },

  renderRiskDistribution(container, suppliers) {
    if (!container) return;
    const counts = { High: 0, Medium: 0, Low: 0 };
    (suppliers || []).forEach((s) => {
      counts[s.risk_level] = (counts[s.risk_level] || 0) + 1;
    });
    const total = (suppliers || []).length || 1;
    const items = [
      { label: "High Risk Suppliers", count: counts.High, color: "var(--pw-red-600)", bg: "var(--pw-red-soft)" },
      { label: "Medium Risk Suppliers", count: counts.Medium, color: "var(--pw-amber-600)", bg: "var(--pw-amber-soft)" },
      { label: "Compliant (Low Risk)", count: counts.Low, color: "var(--pw-emerald-600)", bg: "var(--pw-emerald-soft)" },
    ];
    container.innerHTML = items.map((it) => {
      const pct = Math.round((it.count / total) * 100);
      return `
        <div style="padding:10px 12px;border-radius:10px;background:${it.bg};margin-bottom:9px;">
          <div style="display:flex;justify-content:space-between;font-size:12.5px;font-weight:600;">
            <span style="color:${it.color}">${it.label}</span>
            <span class="tabular-nums">${it.count} (${pct}%)</span>
          </div>
        </div>`;
    }).join("");
  },
};
