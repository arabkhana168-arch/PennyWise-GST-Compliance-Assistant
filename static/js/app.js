/* PennyWise Main SPA Controller — All 9 FinTech SaaS Views & HITL Workflows */

const ROUTE_TITLES = {
  overview: "Executive Overview",
  copilot: "AI Copilot",
  reconciliation: "Invoice Reconciliation",
  suppliers: "Supplier Intelligence",
  eway: "E-way Bill Monitor",
  notices: "Supplier Notice Center",
  knowledge: "GST Knowledge Hub",
  logs: "Activity & Audit Logs",
  settings: "Workspace Settings",
};

const PennyWise = {
  async init() {
    this.applyStoredTheme();
    this.bindGlobalSearch();
    await this.refreshHealth();
    await this.navigate("overview");
  },

  applyStoredTheme() {
    const saved = localStorage.getItem("pw_theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);
  },

  toggleTheme() {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("pw_theme", next);
    showToast(`Switched to ${next} theme`);
  },

  toggleMobileSidebar(open) {
    const sb = document.getElementById("sidebar");
    const ov = document.getElementById("sidebar-overlay");
    sb.classList.toggle("mobile-open", open);
    ov.classList.toggle("open", open);
  },

  async refreshHealth() {
    try {
      const data = await Api.get("/api/health");
      AppState.health = data;
      AppState.demoMode = data.demo_mode;
      const wxo = data.wxo_connection || {};
      const dot = document.getElementById("sidebar-conn-dot");
      const text = document.getElementById("sidebar-conn-text");
      if (wxo.connected) {
        dot.className = "status-dot online";
        text.textContent = "IBM Orchestrate: Connected";
        AppState.copilotMode = "live";
      } else {
        dot.className = "status-dot offline";
        text.textContent = `IBM Agent: ${wxo.status || "Offline"}`;
      }
      const demoPill = document.getElementById("topbar-demo-pill");
      if (demoPill) demoPill.style.display = AppState.demoMode ? "inline-flex" : "none";
    } catch (_) {
      document.getElementById("sidebar-conn-dot").className = "status-dot error";
      document.getElementById("sidebar-conn-text").textContent = "Backend Offline";
    }
  },

  async navigate(route) {
    AppState.route = route;
    this.toggleMobileSidebar(false);
    document.getElementById("topbar-title").textContent = ROUTE_TITLES[route] || "PennyWise";
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.route === route);
    });

    const root = document.getElementById("page-root");
    root.innerHTML = `<div class="card"><div class="skeleton" style="width:35%;margin-bottom:12px;"></div><div class="skeleton" style="width:75%;margin-bottom:10px;"></div><div class="skeleton" style="width:60%;"></div></div>`;

    try {
      if (route === "overview") await this.renderOverview();
      else if (route === "copilot") this.renderCopilot();
      else if (route === "reconciliation") await this.renderReconciliation();
      else if (route === "suppliers") await this.renderSuppliers();
      else if (route === "eway") await this.renderEwayMonitor();
      else if (route === "notices") await this.renderNoticeCenter();
      else if (route === "knowledge") await this.renderKnowledgeHub();
      else if (route === "logs") await this.renderAuditLogs();
      else if (route === "settings") await this.renderSettings();
    } catch (err) {
      root.innerHTML = `<div class="alert alert-critical"><strong>Failed to load view:</strong> ${escapeHtml(err.message)}</div>`;
    }
  },

  updateHeaderIdentity(business, summary, noticesCount) {
    if (business) {
      document.getElementById("topbar-biz-name").textContent = business.name || "";
      document.getElementById("topbar-biz-gstin").textContent = business.gstin || "";
      document.getElementById("sidebar-owner-name").textContent = business.owner_name || "";
      const initials = (business.owner_name || "PW").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
      document.getElementById("sidebar-avatar").textContent = initials;
      document.getElementById("topbar-avatar").textContent = initials;
    }
    if (summary) {
      const mmBadge = document.getElementById("badge-mismatches");
      if (mmBadge) mmBadge.textContent = String(summary.total_mismatches ?? 0);
    }
    if (typeof noticesCount === "number") {
      const nb = document.getElementById("badge-notices");
      if (nb) nb.textContent = String(noticesCount);
    }
  },

  /* =========================================================================
     1. EXECUTIVE OVERVIEW
     ========================================================================= */
  async renderOverview() {
    const data = await Api.get("/api/dashboard");
    AppState.dashboard = data;
    AppState.demoMode = data.demo_mode;
    const s = data.summary;
    this.updateHeaderIdentity(data.business, s, data.notices_count);

    const demoBanner = data.demo_mode
      ? `<div class="alert alert-warning">
          <span><strong>Synthetic Demo Mode:</strong> Figures shown below (including ₹23,400 ITC at risk across 10 invoices) are deterministic results from bundled synthetic MSME demonstration data, not live GST portal data.</span>
        </div>`
      : "";

    const priorityActions = [
      {
        title: "Review missing invoices",
        meta: `${s.missing_invoices} invoice(s) absent in GSTR-2B`,
        route: "reconciliation",
        tone: s.missing_invoices > 0 ? "critical" : "good",
      },
      {
        title: "Contact suppliers",
        meta: `${s.pending_supplier_actions} supplier(s) need follow-up`,
        route: "notices",
        tone: s.pending_supplier_actions > 0 ? "warning" : "good",
      },
      {
        title: "Investigate duplicate entries",
        meta: `${s.duplicate_invoices} duplicate entry detected`,
        route: "reconciliation",
        tone: s.duplicate_invoices > 0 ? "warning" : "good",
      },
      {
        title: "Review e-way bill alerts",
        meta: `${data.eway_summary.expired} expired · ${data.eway_summary.expiring_soon} expiring soon`,
        route: "eway",
        tone: data.eway_summary.expired > 0 ? "critical" : "info",
      },
    ];

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        ${demoBanner}

        <section class="hero-banner">
          <div>
            <h2>Good morning, welcome to PennyWise.</h2>
            <p>Your intelligent GST compliance assistant · Protect Every Rupee. Simplify Every GST Decision.</p>
          </div>
          <div class="hero-actions">
            <button class="btn btn-primary" onclick="PennyWise.navigate('copilot')">Ask AI Copilot</button>
            <button class="btn btn-outline" onclick="PennyWise.navigate('reconciliation')">Open Reconciliation</button>
            <button class="btn btn-outline" onclick="PennyWise.openDemoTour()">7-Step Demo Guide</button>
          </div>
        </section>

        <!-- 4 Executive KPI Cards -->
        <section class="grid-4">
          <div class="kpi-card">
            <div class="kpi-top">
              <span class="kpi-label">Potential ITC at Risk</span>
              <span class="kpi-icon red">₹</span>
            </div>
            <div class="kpi-value tabular-nums" style="color:var(--pw-red-600)">${formatINR(s.potential_itc_at_risk)}</div>
            <div class="kpi-foot">${s.is_demo ? "Synthetic Demo Total" : "Uploaded CSV Total"} · ${s.missing_invoices} missing, ${s.duplicate_invoices} dup, ${s.value_mismatches} tax mismatch</div>
          </div>

          <div class="kpi-card">
            <div class="kpi-top">
              <span class="kpi-label">Total Invoices Analysed</span>
              <span class="kpi-icon emerald">#</span>
            </div>
            <div class="kpi-value tabular-nums">${s.total_records}</div>
            <div class="kpi-foot">${s.exact_matches} exact matches · ${s.fuzzy_matches} typo-based match</div>
          </div>

          <div class="kpi-card">
            <div class="kpi-top">
              <span class="kpi-label">Invoice Mismatches</span>
              <span class="kpi-icon amber">!</span>
            </div>
            <div class="kpi-value tabular-nums">${s.total_mismatches}</div>
            <div class="kpi-foot">${s.fuzzy_matches} fuzzy · ${s.duplicate_invoices} duplicate · ${s.value_mismatches} value · ${s.missing_invoices} missing</div>
          </div>

          <div class="kpi-card">
            <div class="kpi-top">
              <span class="kpi-label">Pending Supplier Actions</span>
              <span class="kpi-icon blue">→</span>
            </div>
            <div class="kpi-value tabular-nums">${s.pending_supplier_actions}</div>
            <div class="kpi-foot">Suppliers awaiting GSTR-1 follow-up or verification</div>
          </div>
        </section>

        <!-- Charts Row -->
        <section class="grid-2-1">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">A. ITC Exposure by Supplier</h3>
                <p class="card-subtitle">Ranked by deterministic ITC at risk (click supplier to inspect)</p>
              </div>
              <button class="btn btn-outline btn-sm" onclick="PennyWise.navigate('suppliers')">All Suppliers</button>
            </div>
            <div id="chart-supplier-exposure"></div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">B. Invoice Reconciliation Overview</h3>
                <p class="card-subtitle">Breakdown across ${s.total_records} purchase register rows</p>
              </div>
            </div>
            <div id="chart-recon-overview"></div>
          </div>
        </section>

        <!-- Second Row: PennyWise Intelligence + Priority Actions + Risk Distribution -->
        <section class="grid-3">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">PennyWise Intelligence</h3>
                <p class="card-subtitle">Grounded strictly in deterministic tool findings</p>
              </div>
              <span class="badge badge-good">Verified Data</span>
            </div>
            <div class="stack-sm">
              ${data.recommendations.map((rec) => `
                <div style="padding:11px 12px;border:1px solid var(--pw-border);border-radius:10px;background:var(--pw-surface-hover);">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;">
                    <strong style="font-size:13px;">${escapeHtml(rec.title)}</strong>
                    ${statusBadge(rec.priority)}
                  </div>
                  <p style="margin:0 0 8px;font-size:12px;color:var(--pw-text-secondary);">${escapeHtml(rec.detail)}</p>
                  <button class="btn btn-outline btn-sm" onclick="PennyWise.navigate('${escapeHtml(rec.action_route)}')">${escapeHtml(rec.action_label)}</button>
                </div>
              `).join("")}
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Priority Actions</h3>
                <p class="card-subtitle">Recommended next compliance steps</p>
              </div>
            </div>
            <div class="stack-sm">
              ${priorityActions.map((act) => `
                <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;border:1px solid var(--pw-border);border-radius:10px;cursor:pointer;" onclick="PennyWise.navigate('${act.route}')">
                  <div>
                    <div style="font-weight:600;font-size:13px;">${escapeHtml(act.title)}</div>
                    <div style="font-size:12px;color:var(--pw-text-muted);">${escapeHtml(act.meta)}</div>
                  </div>
                  ${statusBadge(act.tone)}
                </div>
              `).join("")}
            </div>

            <div style="margin-top:16px;">
              <h4 style="margin:0 0 10px;font-size:13px;font-weight:700;">C. Compliance Risk Distribution</h4>
              <div id="chart-risk-dist"></div>
            </div>
          </div>

          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">D. Recent Activity Timeline</h3>
                <p class="card-subtitle">Live audit events</p>
              </div>
              <button class="btn btn-outline btn-sm" onclick="PennyWise.navigate('logs')">Audit Logs</button>
            </div>
            <div class="timeline">
              ${data.recent_activity.slice(0, 5).map((log) => `
                <div class="timeline-item">
                  <span class="timeline-marker ${log.execution_status === "Error" || log.execution_status === "Blocked" ? "critical" : log.execution_status === "Simulated" ? "warning" : "completed"}"></span>
                  <div style="min-width:0">
                    <div style="font-size:12.5px;font-weight:600;">${escapeHtml(log.action)}</div>
                    <div style="font-size:11.5px;color:var(--pw-text-muted);">${escapeHtml(log.timestamp)} · ${escapeHtml(log.tool_name)}</div>
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
        </section>

        <!-- How PennyWise Works Architecture Strip -->
        <section class="card">
          <div class="card-header" style="margin-bottom:10px;">
            <div>
              <h3 class="card-title">How PennyWise Works</h3>
              <p class="card-subtitle">Agentic AI architecture with deterministic verification &amp; mandatory human governance</p>
            </div>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:12.5px;font-weight:600;">
            <span class="badge badge-neutral">1. User Input</span><span>→</span>
            <span class="badge badge-info">2. IBM watsonx Orchestrate Agent</span><span>→</span>
            <span class="badge badge-good">3. Deterministic Python Tools</span><span>→</span>
            <span class="badge badge-info">4. GST Knowledge Base</span><span>→</span>
            <span class="badge badge-good">5. Verified Results</span><span>→</span>
            <span class="badge badge-warning">6. Human Owner Approval (HITL)</span>
          </div>
        </section>
      </div>
    `;

    Charts.renderItcExposureBySupplier(document.getElementById("chart-supplier-exposure"), data.suppliers);
    Charts.renderReconOverview(document.getElementById("chart-recon-overview"), s);
    Charts.renderRiskDistribution(document.getElementById("chart-risk-dist"), data.suppliers);
  },

  /* =========================================================================
     2. AI COPILOT
     ========================================================================= */
  renderCopilot() {
    const root = document.getElementById("page-root");
    const conv = AppState.chatConversations.find((c) => c.id === AppState.activeConversationId) || AppState.chatConversations[0];
    const wxo = (AppState.health && AppState.health.wxo_connection) || {};
    const prompts = [
      "Analyse my purchase register.",
      "Show my ITC at risk.",
      "Find missing invoices.",
      "Check my e-way bill.",
      "Draft a supplier notice.",
      "Explain GSTR-2B.",
    ];

    root.innerHTML = `
      <div class="copilot-layout">
        <aside class="card copilot-sidebar">
          <button class="btn btn-primary" style="width:100%;" onclick="PennyWise.newChatSession()">+ New Conversation</button>
          <div style="font-size:11.5px;font-weight:700;color:var(--pw-text-muted);text-transform:uppercase;margin-top:6px;">Conversation History</div>
          <div class="stack-sm">
            ${AppState.chatConversations.map((c) => `
              <button class="btn ${c.id === conv.id ? "btn-secondary" : "btn-outline"} btn-sm" style="justify-content:flex-start;text-align:left;" onclick="PennyWise.selectChatSession('${escapeHtml(c.id)}')">
                ${escapeHtml(c.title)} (${c.messages.length})
              </button>
            `).join("")}
          </div>

          <div style="margin-top:auto;padding-top:12px;border-top:1px solid var(--pw-border);font-size:12px;">
            <div style="font-weight:700;margin-bottom:6px;">Execution Mode</div>
            <select id="copilot-mode-select" class="select" onchange="AppState.copilotMode=this.value;PennyWise.renderCopilot();">
              <option value="live" ${AppState.copilotMode === "live" ? "selected" : ""}>Live IBM watsonx Orchestrate</option>
              <option value="demo" ${AppState.copilotMode === "demo" ? "selected" : ""}>Demo Copilot (Python Tools)</option>
            </select>
            <div style="margin-top:8px;color:var(--pw-text-muted);font-size:11.5px;">
              ${AppState.copilotMode === "live"
                ? (wxo.connected ? "Connected to IBM Orchestrate agent." : `Live IBM Agent: ${escapeHtml(wxo.status || "Requires Config")} — errors are reported honestly without fake replies.`)
                : "Demo Mode routes prompts deterministically through Python tools. Switch to Live mode when IBM credentials are active."}
            </div>
          </div>
        </aside>

        <section class="card copilot-main">
          <div class="copilot-header">
            <div>
              <h3 class="card-title">PennyWise AI Copilot</h3>
              <p class="card-subtitle">${AppState.copilotMode === "live" ? "Live IBM watsonx Orchestrate Agent Channel" : "Synthetic Demo Mode · Grounded in Deterministic Python Tools"}</p>
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
              ${statusBadge(AppState.copilotMode === "live" ? (wxo.connected ? "Live Agent Ready" : "Live Agent Offline") : "Demo Mode")}
            </div>
          </div>

          <div class="copilot-messages" id="copilot-messages">
            ${conv.messages.map((m, idx) => this.renderChatMessageHTML(m, idx)).join("")}
          </div>

          <div class="copilot-composer">
            <div class="prompt-chips">
              ${prompts.map((p) => `<button class="chip-btn" onclick="PennyWise.sendCopilotMessage('${escapeHtml(p)}')">${escapeHtml(p)}</button>`).join("")}
            </div>
            <div class="composer-row">
              <input id="copilot-input" class="input" type="text" placeholder="Ask PennyWise about ITC exposure, missing invoices, e-way bills, or GSTR-2B..." onkeydown="if(event.key==='Enter') PennyWise.sendCopilotFromInput()" />
              <button id="copilot-send-btn" class="btn btn-primary" onclick="PennyWise.sendCopilotFromInput()">Send</button>
            </div>
          </div>
        </section>
      </div>
    `;

    const msgBox = document.getElementById("copilot-messages");
    if (msgBox) msgBox.scrollTop = msgBox.scrollHeight;
  },

  renderChatMessageHTML(m, idx) {
    const isUser = m.role === "user";
    const formattedBody = escapeHtml(m.content)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\n/g, "<br/>");

    const widgetsHtml = (m.widgets || []).map((w) => this.renderChatWidget(w)).join("");
    const errorHtml = m.isError
      ? `<div class="alert alert-critical" style="margin-top:8px;">
          <div>
            <strong>Connection / Agent Error:</strong> ${escapeHtml(m.content)}
            <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-outline btn-sm" onclick="PennyWise.retryChatMessage(${idx})">Retry Live Request</button>
              <button class="btn btn-primary btn-sm" onclick="AppState.copilotMode='demo';PennyWise.renderCopilot();">Switch to Demo Mode</button>
            </div>
          </div>
        </div>`
      : `<div>${formattedBody}</div>${widgetsHtml}`;

    return `
      <div class="chat-msg ${isUser ? "user" : "ai"}">
        <div class="chat-avatar ${isUser ? "user" : "ai"}">${isUser ? "You" : "PW"}</div>
        <div class="chat-bubble">
          ${m.isError ? errorHtml : `<div>${formattedBody}</div>${widgetsHtml}`}
          <div class="chat-meta">
            <span>${escapeHtml(m.timestamp || "")}${m.toolBadge ? " · " + escapeHtml(m.toolBadge) : ""}</span>
            ${!isUser && !m.isError ? `<button class="chip-btn" style="padding:2px 8px;font-size:11px;" onclick="PennyWise.copyText(${idx})">Copy</button>` : ""}
          </div>
        </div>
      </div>`;
  },

  renderChatWidget(w) {
    if (w.type === "financial_summary") {
      return `
        <div style="margin-top:12px;padding:12px;border-radius:10px;background:var(--pw-surface);border:1px solid var(--pw-border);">
          <div style="font-weight:700;font-size:12.5px;margin-bottom:8px;">${escapeHtml(w.title)}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;">
            ${(w.metrics || []).map((mt) => `
              <div style="padding:8px;border-radius:8px;background:var(--pw-surface-muted);">
                <div style="font-size:11px;color:var(--pw-text-muted);">${escapeHtml(mt.label)}</div>
                <div class="tabular-nums" style="font-weight:700;font-size:14px;">${escapeHtml(mt.value)}</div>
              </div>
            `).join("")}
          </div>
        </div>`;
    }
    if (w.type === "table") {
      return `
        <div class="table-wrap" style="margin-top:12px;background:var(--pw-surface);">
          <table class="data-table">
            <thead><tr>${(w.columns || []).map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr></thead>
            <tbody>${(w.rows || []).map((r) => `<tr>${r.map((cell) => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("")}</tbody>
          </table>
        </div>`;
    }
    if (w.type === "supplier_card") {
      return `
        <div style="margin-top:12px;padding:12px;border-radius:10px;background:var(--pw-surface);border:1px solid var(--pw-border);">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${escapeHtml(w.supplier_name)}</strong>
            <span class="badge badge-critical">${formatINR(w.exposure)} at risk</span>
          </div>
          <div style="font-size:12px;color:var(--pw-text-muted);margin:4px 0;">GSTIN: ${escapeHtml(w.supplier_gstin)} · Missing: ${w.missing_count} · Mismatches: ${w.mismatches}</div>
          <div style="font-size:12.5px;margin-top:6px;">${escapeHtml(w.recommended_action)}</div>
        </div>`;
    }
    if (w.type === "notice_preview") {
      return `
        <div style="margin-top:10px;padding:10px 12px;border-radius:10px;background:var(--pw-amber-soft);border:1px solid rgba(217,119,6,0.25);display:flex;justify-content:space-between;align-items:center;gap:10px;">
          <div style="font-size:12.5px;"><strong>Notice Ready:</strong> ${escapeHtml(w.supplier_name)} (${escapeHtml(w.invoice_number)}) · ${escapeHtml(w.status)}</div>
          <button class="btn btn-primary btn-sm" onclick="PennyWise.navigate('notices')">Open Notice Center</button>
        </div>`;
    }
    if (w.type === "warning") {
      return `<div class="alert alert-warning" style="margin-top:10px;"><div><strong>${escapeHtml(w.title)}:</strong> ${escapeHtml(w.body)}</div></div>`;
    }
    if (w.type === "gst_explanation") {
      return `
        <div style="margin-top:10px;padding:10px 12px;border-radius:10px;background:var(--pw-blue-soft);font-size:12px;">
          <div><strong>Source:</strong> ${escapeHtml(w.source)}</div>
          <div style="margin-top:4px;color:var(--pw-text-muted);">${escapeHtml(w.disclaimer)}</div>
        </div>`;
    }
    return "";
  },

  newChatSession() {
    const id = `conv-${Date.now()}`;
    AppState.chatConversations.unshift({
      id,
      title: `Session ${AppState.chatConversations.length + 1}`,
      threadId: null,
      messages: [
        {
          role: "assistant",
          content: "Hello! I'm PennyWise, your AI-powered GST compliance assistant.\n\nI can help you reconcile invoices, identify ITC exposure, check e-way bill information and prepare supplier notices.",
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          widgets: [],
        },
      ],
    });
    AppState.activeConversationId = id;
    this.renderCopilot();
  },

  selectChatSession(id) {
    AppState.activeConversationId = id;
    this.renderCopilot();
  },

  copyText(msgIdx) {
    const conv = AppState.chatConversations.find((c) => c.id === AppState.activeConversationId);
    if (!conv || !conv.messages[msgIdx]) return;
    navigator.clipboard.writeText(conv.messages[msgIdx].content);
    showToast("Response copied to clipboard");
  },

  sendCopilotFromInput() {
    const inp = document.getElementById("copilot-input");
    if (!inp) return;
    const text = inp.value.trim();
    if (!text) return;
    inp.value = "";
    this.sendCopilotMessage(text);
  },

  async retryChatMessage(errIdx) {
    const conv = AppState.chatConversations.find((c) => c.id === AppState.activeConversationId);
    if (!conv) return;
    const prevUser = [...conv.messages.slice(0, errIdx)].reverse().find((m) => m.role === "user");
    if (prevUser) await this.sendCopilotMessage(prevUser.content);
  },

  async sendCopilotMessage(text) {
    const conv = AppState.chatConversations.find((c) => c.id === AppState.activeConversationId);
    if (!conv) return;
    const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    if (conv.messages.length <= 1) conv.title = text.slice(0, 26) + (text.length > 26 ? "…" : "");

    conv.messages.push({ role: "user", content: text, timestamp: now });
    this.renderCopilot();

    const box = document.getElementById("copilot-messages");
    const typing = document.createElement("div");
    typing.className = "chat-msg ai";
    typing.innerHTML = `<div class="chat-avatar ai">PW</div><div class="chat-bubble"><em>Thinking &amp; running deterministic checks...</em></div>`;
    box.appendChild(typing);
    box.scrollTop = box.scrollHeight;

    try {
      const resp = await Api.post("/api/copilot/chat", {
        message: text,
        mode: AppState.copilotMode,
        thread_id: conv.threadId,
      });
      if (resp.thread_id) conv.threadId = resp.thread_id;
      conv.messages.push({
        role: "assistant",
        content: resp.reply,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        widgets: resp.widgets || [],
        toolBadge: resp.tool_badge || (resp.mode === "live" ? "IBM watsonx Orchestrate" : "Demo Mode"),
      });
    } catch (err) {
      conv.messages.push({
        role: "assistant",
        content: err.message,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        isError: true,
        toolBadge: "Live Mode Error",
      });
    }
    this.renderCopilot();
  },

  /* =========================================================================
     3. INVOICE RECONCILIATION CENTER
     ========================================================================= */
  async renderReconciliation() {
    const data = await Api.get("/api/reconciliation");
    AppState.reconciliation = data;
    this.updateHeaderIdentity(null, data.summary, null);

    const s = data.summary;
    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="hero-banner">
          <div>
            <h2>Invoice Reconciliation</h2>
            <p>Compare your purchase records with GSTR-2B and identify potential ITC exposure. All math comes from the Python reconciliation engine.</p>
          </div>
          <div class="hero-actions">
            <button class="btn btn-outline" onclick="PennyWise.runDemoReconciliation()">Use Demo Dataset</button>
            <a class="btn btn-outline" href="/api/reconciliation/export" download>Export CSV</a>
          </div>
        </div>

        <!-- Upload CSV Panel -->
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Upload CSV Files (Purchase Register &amp; GSTR-2B)</h3>
              <p class="card-subtitle">Required columns: <code>invoice_number</code>, <code>invoice_date</code>, <code>supplier_name</code>, <code>supplier_gstin</code>, <code>taxable_value</code>, <code>gst_amount</code> (or <code>cgst+sgst+igst</code>)</p>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <a class="btn btn-outline btn-sm" href="/api/reconciliation/template/purchase_register" download>Sample Purchase CSV</a>
              <a class="btn btn-outline btn-sm" href="/api/reconciliation/template/gstr2b" download>Sample GSTR-2B CSV</a>
            </div>
          </div>
          <form id="csv-upload-form" onsubmit="PennyWise.handleCsvUpload(event)" style="display:grid;grid-template-columns:1fr 1fr auto;gap:12px;align-items:end;">
            <div class="form-group">
              <label class="form-label" for="purchase-csv-input">Purchase Register CSV</label>
              <input id="purchase-csv-input" name="purchase_register" type="file" accept=".csv" class="input" required />
            </div>
            <div class="form-group">
              <label class="form-label" for="gstr2b-csv-input">GSTR-2B CSV</label>
              <input id="gstr2b-csv-input" name="gstr2b" type="file" accept=".csv" class="input" required />
            </div>
            <button type="submit" class="btn btn-primary" id="csv-upload-btn">Run Python Reconciliation</button>
          </form>
          <div id="csv-upload-feedback" style="margin-top:10px;"></div>
        </div>

        <!-- Summary Strip -->
        <div class="grid-4">
          <div class="kpi-card"><div class="kpi-label">Records Processed</div><div class="kpi-value tabular-nums">${s.total_records}</div><div class="kpi-foot">${s.is_demo ? "Synthetic Demo Dataset" : "Uploaded CSV Dataset"}</div></div>
          <div class="kpi-card"><div class="kpi-label">Exact / Fuzzy Matches</div><div class="kpi-value tabular-nums" style="color:var(--pw-emerald-600)">${s.exact_matches} / ${s.fuzzy_matches}</div><div class="kpi-foot">Exact matched / Typo fuzzy match</div></div>
          <div class="kpi-card"><div class="kpi-label">Missing / Duplicate / Mismatch</div><div class="kpi-value tabular-nums" style="color:var(--pw-amber-600)">${s.missing_invoices} / ${s.duplicate_invoices} / ${s.value_mismatches}</div><div class="kpi-foot">GST Difference: ${formatINR(s.total_tax_difference)}</div></div>
          <div class="kpi-card"><div class="kpi-label">Potential ITC Exposure</div><div class="kpi-value tabular-nums" style="color:var(--pw-red-600)">${formatINR(s.potential_itc_at_risk)}</div><div class="kpi-foot">Books GST: ${formatINR(s.total_books_gst)}</div></div>
        </div>

        <!-- Filter & Table Card -->
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
            <div style="display:flex;gap:6px;flex-wrap:wrap;" id="recon-filter-pills">
              ${["All", "Matched", "Fuzzy Matched", "Missing", "Duplicate", "Value Mismatch"].map((st) => `
                <button class="btn btn-sm ${AppState.reconFilters.status === st ? "btn-primary" : "btn-outline"}" onclick="PennyWise.setReconFilter('${st}')">${st}</button>
              `).join("")}
            </div>
            <input class="input" style="max-width:260px;" type="search" placeholder="Filter invoice or supplier..." value="${escapeHtml(AppState.reconFilters.search)}" oninput="PennyWise.setReconSearch(this.value)" />
          </div>

          <div class="table-wrap" id="recon-table-container"></div>
          <div id="recon-pagination" style="display:flex;justify-content:space-between;align-items:center;margin-top:12px;"></div>
        </div>
      </div>
    `;
    this.renderReconTable();
  },

  setReconFilter(status) {
    AppState.reconFilters.status = status;
    AppState.reconFilters.page = 1;
    this.renderReconciliation();
  },

  setReconSearch(val) {
    AppState.reconFilters.search = val;
    AppState.reconFilters.page = 1;
    this.renderReconTable();
  },

  sortReconBy(key) {
    const f = AppState.reconFilters;
    if (f.sortKey === key) f.sortDir = f.sortDir === "asc" ? "desc" : "asc";
    else { f.sortKey = key; f.sortDir = "desc"; }
    this.renderReconTable();
  },

  renderReconTable() {
    const container = document.getElementById("recon-table-container");
    const pagEl = document.getElementById("recon-pagination");
    if (!container || !AppState.reconciliation) return;

    const f = AppState.reconFilters;
    let rows = [...AppState.reconciliation.records];
    if (f.status !== "All") rows = rows.filter((r) => r.match_status === f.status);
    if (f.search.trim()) {
      const q = f.search.trim().toLowerCase();
      rows = rows.filter((r) =>
        r.supplier_name.toLowerCase().includes(q) ||
        r.invoice_number.toLowerCase().includes(q) ||
        r.supplier_gstin.toLowerCase().includes(q)
      );
    }

    rows.sort((a, b) => {
      const va = a[f.sortKey];
      const vb = b[f.sortKey];
      const cmp = typeof va === "number" ? va - vb : String(va).localeCompare(String(vb));
      return f.sortDir === "asc" ? cmp : -cmp;
    });

    const total = rows.length;
    const totalPages = Math.max(1, Math.ceil(total / f.pageSize));
    if (f.page > totalPages) f.page = totalPages;
    const start = (f.page - 1) * f.pageSize;
    const pageRows = rows.slice(start, start + f.pageSize);

    if (!pageRows.length) {
      container.innerHTML = `<div style="padding:28px;text-align:center;color:var(--pw-text-muted);">No invoice records match the current filter.</div>`;
      pagEl.innerHTML = "";
      return;
    }

    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th onclick="PennyWise.sortReconBy('supplier_name')">Supplier</th>
            <th onclick="PennyWise.sortReconBy('invoice_number')">Invoice #</th>
            <th onclick="PennyWise.sortReconBy('books_taxable_value')">Books Value</th>
            <th onclick="PennyWise.sortReconBy('gstr2b_taxable_value')">GSTR-2B Value</th>
            <th onclick="PennyWise.sortReconBy('books_gst')">Books GST</th>
            <th onclick="PennyWise.sortReconBy('gstr2b_gst')">GSTR-2B GST</th>
            <th onclick="PennyWise.sortReconBy('match_status')">Match Status</th>
            <th onclick="PennyWise.sortReconBy('potential_itc_exposure')">ITC Exposure</th>
            <th>Recommended Action</th>
          </tr>
        </thead>
        <tbody>
          ${pageRows.map((r) => `
            <tr class="clickable" onclick="PennyWise.openInvoiceDrawer('${escapeHtml(r.record_id)}')">
              <td><strong>${escapeHtml(r.supplier_name)}</strong><div style="font-size:11px;color:var(--pw-text-muted);font-family:var(--pw-font-mono);">${escapeHtml(r.supplier_gstin)}</div></td>
              <td><strong>${escapeHtml(r.invoice_number)}</strong><div style="font-size:11px;color:var(--pw-text-muted);">${escapeHtml(r.invoice_date)}</div></td>
              <td class="tabular-nums">${formatINR(r.books_taxable_value)}</td>
              <td class="tabular-nums">${formatINR(r.gstr2b_taxable_value)}</td>
              <td class="tabular-nums">${formatINR(r.books_gst)}</td>
              <td class="tabular-nums">${formatINR(r.gstr2b_gst)}</td>
              <td>${statusBadge(r.match_status)}</td>
              <td class="tabular-nums" style="font-weight:700;color:${r.potential_itc_exposure > 0 ? "var(--pw-red-600)" : "var(--pw-emerald-600)"}">${formatINR(r.potential_itc_exposure)}</td>
              <td style="max-width:220px;font-size:12px;color:var(--pw-text-secondary);">${escapeHtml(r.recommended_action)}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;

    pagEl.innerHTML = `
      <span style="font-size:12.5px;color:var(--pw-text-muted);">Showing ${start + 1}–${Math.min(start + f.pageSize, total)} of ${total} record(s)</span>
      <div style="display:flex;gap:8px;">
        <button class="btn btn-outline btn-sm" ${f.page <= 1 ? "disabled" : ""} onclick="AppState.reconFilters.page--;PennyWise.renderReconTable()">Prev</button>
        <span style="font-size:12.5px;align-self:center;">Page ${f.page} / ${totalPages}</span>
        <button class="btn btn-outline btn-sm" ${f.page >= totalPages ? "disabled" : ""} onclick="AppState.reconFilters.page++;PennyWise.renderReconTable()">Next</button>
      </div>
    `;
  },

  openInvoiceDrawer(recordId) {
    const rec = (AppState.reconciliation?.records || []).find((r) => r.record_id === recordId);
    if (!rec) return;
    const el = document.getElementById("detail-drawer-content");
    el.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
        <h3 style="margin:0;">Invoice Comparison Detail</h3>
        <button class="btn btn-outline btn-sm" onclick="PennyWise.closeDrawer()">Close</button>
      </div>
      <div class="stack-md">
        <div class="card" style="padding:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${escapeHtml(rec.invoice_number)}</strong>
            ${statusBadge(rec.match_status)}
          </div>
          <div style="font-size:12.5px;color:var(--pw-text-muted);margin-top:4px;">${escapeHtml(rec.supplier_name)} · ${escapeHtml(rec.supplier_gstin)}</div>
        </div>

        <div class="grid-2">
          <div class="card" style="padding:14px;">
            <div style="font-size:11px;color:var(--pw-text-muted);text-transform:uppercase;">Purchase Register (Books)</div>
            <div style="margin-top:6px;">Invoice: <strong>${escapeHtml(rec.invoice_number)}</strong></div>
            <div>Date: ${escapeHtml(rec.invoice_date)}</div>
            <div>Taxable: <strong class="tabular-nums">${formatINR(rec.books_taxable_value)}</strong></div>
            <div>GST: <strong class="tabular-nums">${formatINR(rec.books_gst)}</strong></div>
          </div>
          <div class="card" style="padding:14px;">
            <div style="font-size:11px;color:var(--pw-text-muted);text-transform:uppercase;">GSTR-2B Statement</div>
            <div style="margin-top:6px;">Invoice: <strong>${escapeHtml(rec.gstr2b_invoice_number)}</strong></div>
            <div>Date: ${escapeHtml(rec.gstr2b_invoice_date)}</div>
            <div>Taxable: <strong class="tabular-nums">${formatINR(rec.gstr2b_taxable_value)}</strong></div>
            <div>GST: <strong class="tabular-nums">${formatINR(rec.gstr2b_gst)}</strong></div>
          </div>
        </div>

        <div class="alert ${rec.potential_itc_exposure > 0 ? "alert-critical" : "alert-info"}">
          <div>
            <strong>Potential ITC Exposure: ${formatINR(rec.potential_itc_exposure)}</strong>
            <div style="margin-top:4px;">${escapeHtml(rec.details)}</div>
            <div style="margin-top:6px;"><strong>Recommended Action:</strong> ${escapeHtml(rec.recommended_action)}</div>
          </div>
        </div>

        ${rec.match_status !== "Matched" ? `
          <button class="btn btn-primary" onclick="PennyWise.closeDrawer();PennyWise.prefillNotice('${escapeHtml(rec.supplier_gstin)}','${escapeHtml(rec.invoice_number)}')">
            Prepare Supplier Notice in Notice Center
          </button>
        ` : ""}
      </div>
    `;
    document.getElementById("detail-drawer").classList.add("open");
  },

  async runDemoReconciliation() {
    await Api.post("/api/reconciliation/demo", {});
    AppState.demoMode = true;
    showToast("Loaded synthetic demo dataset (₹23,400 ITC at risk)");
    await this.refreshHealth();
    await this.renderReconciliation();
  },

  async handleCsvUpload(evt) {
    evt.preventDefault();
    const form = evt.target;
    const fd = new FormData(form);
    const fb = document.getElementById("csv-upload-feedback");
    const btn = document.getElementById("csv-upload-btn");
    btn.disabled = true;
    btn.textContent = "Reconciling...";
    fb.innerHTML = "";
    try {
      const res = await Api.upload("/api/reconciliation/upload", fd);
      AppState.reconciliation = res;
      AppState.demoMode = false;
      showToast(`Reconciled ${res.summary.total_records} rows via Python engine`);
      await this.refreshHealth();
      await this.renderReconciliation();
    } catch (err) {
      fb.innerHTML = `<div class="alert alert-critical"><div><strong>CSV Validation Failed:</strong> ${escapeHtml(err.message)}</div></div>`;
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Python Reconciliation";
    }
  },

  /* =========================================================================
     4. SUPPLIER INTELLIGENCE
     ========================================================================= */
  async renderSuppliers() {
    const data = await Api.get("/api/suppliers");
    AppState.suppliers = data.suppliers || [];
    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="hero-banner">
          <div>
            <h2>Supplier Intelligence &amp; Risk Ranking</h2>
            <p>Vendors ranked by actual ITC exposure computed from reconciliation results. ${data.is_demo ? "Synthetic demo suppliers only." : ""}</p>
          </div>
        </div>

        <div class="card">
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Supplier Name</th>
                  <th>GSTIN</th>
                  <th>Total Purchase</th>
                  <th>Potential ITC Exposure</th>
                  <th>Mismatches</th>
                  <th>Missing</th>
                  <th>Duplicate</th>
                  <th>Risk</th>
                  <th>Last Follow-up Status</th>
                </tr>
              </thead>
              <tbody>
                ${AppState.suppliers.map((s) => `
                  <tr class="clickable" onclick="PennyWise.openSupplierDetail('${escapeHtml(s.supplier_gstin)}')">
                    <td><strong>${escapeHtml(s.supplier_name)}</strong></td>
                    <td style="font-family:var(--pw-font-mono);font-size:12px;">${escapeHtml(s.supplier_gstin)}</td>
                    <td class="tabular-nums">${formatINR(s.total_purchase_value)}</td>
                    <td class="tabular-nums" style="font-weight:700;color:${s.potential_itc_exposure > 0 ? "var(--pw-red-600)" : "var(--pw-emerald-600)"}">${formatINR(s.potential_itc_exposure)}</td>
                    <td class="tabular-nums">${s.mismatches + s.fuzzy_matches}</td>
                    <td class="tabular-nums">${s.missing_count}</td>
                    <td class="tabular-nums">${s.duplicate_count}</td>
                    <td>${statusBadge(s.risk_level)}</td>
                    <td style="font-size:12px;">${escapeHtml(s.last_follow_up)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  },

  async openSupplierDetail(gstin) {
    try {
      const data = await Api.get(`/api/suppliers/${encodeURIComponent(gstin)}`);
      const s = data.supplier;
      const el = document.getElementById("detail-drawer-content");
      el.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">
          <h3 style="margin:0;">Supplier Risk Profile</h3>
          <button class="btn btn-outline btn-sm" onclick="PennyWise.closeDrawer()">Close</button>
        </div>
        <div class="stack-md">
          <div class="card" style="padding:14px;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${escapeHtml(s.supplier_name)}</strong>
              ${statusBadge(s.risk_level)}
            </div>
            <div style="font-size:12px;color:var(--pw-text-muted);font-family:var(--pw-font-mono);margin-top:4px;">GSTIN: ${escapeHtml(s.supplier_gstin)}</div>
            <div style="margin-top:10px;display:flex;justify-content:space-between;font-size:13px;">
              <span>Potential ITC Exposure:</span>
              <strong class="tabular-nums" style="color:var(--pw-red-600);">${formatINR(s.potential_itc_exposure)}</strong>
            </div>
          </div>

          <div>
            <h4 style="margin:0 0 8px;font-size:13px;">Invoice History (${data.invoices.length})</h4>
            <div class="stack-sm">
              ${data.invoices.map((inv) => `
                <div style="padding:10px;border:1px solid var(--pw-border);border-radius:10px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;">
                    <strong>${escapeHtml(inv.invoice_number)}</strong>
                    ${statusBadge(inv.match_status)}
                  </div>
                  <div style="font-size:12px;color:var(--pw-text-muted);margin-top:3px;">Date: ${escapeHtml(inv.invoice_date)} · Books GST: ${formatINR(inv.books_gst)} · Exposure: ${formatINR(inv.potential_itc_exposure)}</div>
                  ${inv.match_status !== "Matched" ? `<button class="btn btn-outline btn-sm" style="margin-top:8px;" onclick="PennyWise.closeDrawer();PennyWise.prefillNotice('${escapeHtml(s.supplier_gstin)}','${escapeHtml(inv.invoice_number)}')">Draft Notice</button>` : ""}
                </div>
              `).join("")}
            </div>
          </div>

          <div>
            <h4 style="margin:0 0 8px;font-size:13px;">Notice History (${data.notices.length})</h4>
            ${data.notices.length ? data.notices.map((n) => `
              <div style="padding:10px;border:1px solid var(--pw-border);border-radius:10px;margin-bottom:8px;">
                <div style="display:flex;justify-content:space-between;"><strong>${escapeHtml(n.notice_id)}</strong>${statusBadge(n.approval_status)}</div>
                <div style="font-size:12px;color:var(--pw-text-muted);">${escapeHtml(n.language)} · ${escapeHtml(n.delivery_status)}</div>
              </div>
            `).join("") : `<div style="font-size:12.5px;color:var(--pw-text-muted);">No notices generated yet for this supplier.</div>`}
          </div>

          <div class="alert alert-info"><div><strong>Recommended Next Action:</strong> ${escapeHtml(s.recommended_action)}</div></div>
        </div>
      `;
      document.getElementById("detail-drawer").classList.add("open");
    } catch (err) {
      showToast(err.message, "error");
    }
  },

  /* =========================================================================
     5. E-WAY BILL MONITOR
     ========================================================================= */
  async renderEwayMonitor() {
    const data = await Api.get("/api/eway-bills");
    AppState.ewayData = data;
    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="alert alert-warning">
          <div><strong>Legal &amp; Portal Verification Notice:</strong> ${escapeHtml(data.legal_notice)}</div>
        </div>

        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Check E-Way Bill (check_eway_bill Tool)</h3>
                <p class="card-subtitle">Enter an E-Way Bill number (e.g. 141098273645) or Invoice number (e.g. NBC-1109)</p>
              </div>
            </div>
            <form onsubmit="PennyWise.handleEwayCheck(event)" class="stack-md">
              <div class="grid-2">
                <div class="form-group">
                  <label class="form-label">E-Way Bill Number</label>
                  <input id="ewb-number-input" class="input" placeholder="e.g. 141098273645" />
                </div>
                <div class="form-group">
                  <label class="form-label">Invoice Number</label>
                  <input id="ewb-invoice-input" class="input" placeholder="e.g. HSA-2026-518" />
                </div>
              </div>
              <div class="grid-2">
                <div class="form-group">
                  <label class="form-label">Goods Value (Optional, ₹)</label>
                  <input id="ewb-value-input" type="number" class="input" placeholder="e.g. 59000" />
                </div>
                <div class="form-group">
                  <label class="form-label">Invoice Date (Optional)</label>
                  <input id="ewb-date-input" type="date" class="input" />
                </div>
              </div>
              <button type="submit" class="btn btn-primary">Run check_eway_bill Verification</button>
            </form>
          </div>

          <div class="card" id="eway-detail-card">
            ${this.renderEwayDetailCard(data.records[0])}
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Monitored E-Way Bills (${data.is_demo ? "Synthetic Demo Records" : "Records"})</h3>
              <p class="card-subtitle">Click any row to inspect validity timeline and compliance warnings</p>
            </div>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>EWB Number</th>
                  <th>Invoice #</th>
                  <th>Supplier</th>
                  <th>Goods Value</th>
                  <th>Distance</th>
                  <th>Expiry / Validity</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                ${data.records.map((r, i) => `
                  <tr class="clickable" onclick="document.getElementById('eway-detail-card').innerHTML=PennyWise.renderEwayDetailCard(AppState.ewayData.records[${i}])">
                    <td style="font-family:var(--pw-font-mono);font-weight:600;">${escapeHtml(r.ewb_number)}</td>
                    <td>${escapeHtml(r.invoice_number)}</td>
                    <td>${escapeHtml(r.supplier_name)}</td>
                    <td class="tabular-nums">${r.goods_value ? formatINR(r.goods_value) : "N/A"}</td>
                    <td>${r.distance_km ? `${r.distance_km} km` : "N/A"}</td>
                    <td style="font-size:12px;">${escapeHtml(r.remaining_validity)}</td>
                    <td>${statusBadge(r.validation_status)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  },

  renderEwayDetailCard(rec) {
    if (!rec) return `<div style="color:var(--pw-text-muted);">Select an e-way bill to inspect details.</div>`;
    return `
      <div class="stack-md">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <div>
            <h3 class="card-title">EWB ${escapeHtml(rec.ewb_number)}</h3>
            <p class="card-subtitle">Invoice ${escapeHtml(rec.invoice_number)} · ${escapeHtml(rec.supplier_name)}</p>
          </div>
          ${statusBadge(rec.validation_status)}
        </div>
        <div style="font-size:12.5px;display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <div><strong>Goods Value:</strong> ${rec.goods_value ? formatINR(rec.goods_value) : "Not Provided"}</div>
          <div><strong>Invoice Date:</strong> ${escapeHtml(rec.invoice_date || "N/A")}</div>
          <div><strong>Route:</strong> ${escapeHtml(rec.from_place || "N/A")} → ${escapeHtml(rec.to_place || "N/A")}</div>
          <div><strong>Distance:</strong> ${rec.distance_km ? `${rec.distance_km} km` : "Unavailable"}</div>
        </div>
        <div>
          <strong style="font-size:12.5px;">Validity Timeline</strong>
          <div class="timeline" style="margin-top:8px;">
            ${(rec.timeline || []).map((t) => `
              <div class="timeline-item">
                <span class="timeline-marker ${t.state}"></span>
                <div><strong style="font-size:12.5px;">${escapeHtml(t.stage)}</strong><div style="font-size:12px;color:var(--pw-text-muted);">${escapeHtml(t.timestamp)}</div></div>
              </div>
            `).join("")}
          </div>
        </div>
        <div class="stack-sm">
          ${(rec.warnings || []).map((w) => `<div class="alert alert-warning" style="padding:8px 11px;font-size:12px;">${escapeHtml(w)}</div>`).join("")}
        </div>
      </div>
    `;
  },

  async handleEwayCheck(evt) {
    evt.preventDefault();
    try {
      const res = await Api.post("/api/eway-bills/check", {
        ewb_number: document.getElementById("ewb-number-input").value,
        invoice_number: document.getElementById("ewb-invoice-input").value,
        goods_value: document.getElementById("ewb-value-input").value,
        invoice_date: document.getElementById("ewb-date-input").value,
      });
      document.getElementById("eway-detail-card").innerHTML = this.renderEwayDetailCard(res.record);
      showToast(`E-Way check complete: ${res.record.validation_status}`);
    } catch (err) {
      showToast(err.message, "error");
    }
  },

  /* =========================================================================
     6. NOTICE CENTER — HUMAN-IN-THE-LOOP APPROVAL WORKFLOW
     ========================================================================= */
  prefillNotice(gstin, invoiceNo) {
    AppState._prefillNotice = { gstin, invoiceNo };
    this.navigate("notices");
  },

  async renderNoticeCenter() {
    const [supData, reconData, noticesData] = await Promise.all([
      Api.get("/api/suppliers"),
      Api.get("/api/reconciliation"),
      Api.get("/api/notices"),
    ]);
    AppState.suppliers = supData.suppliers || [];
    AppState.reconciliation = reconData;
    AppState.notices = noticesData.notices || [];

    const pre = AppState._prefillNotice;
    const defaultSupplier = pre ? pre.gstin : (AppState.suppliers.find((s) => s.potential_itc_exposure > 0)?.supplier_gstin || AppState.suppliers[0]?.supplier_gstin || "");
    const activeNotice = AppState.notices.find((n) => n.notice_id === AppState.selectedNoticeId) || AppState.notices[0] || null;
    if (activeNotice) AppState.selectedNoticeId = activeNotice.notice_id;

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="hero-banner">
          <div>
            <h2>Supplier Notice Center</h2>
            <p>Generate localized GST discrepancy notices (English, Bengali, Hindi) with mandatory Business Owner Human-in-the-Loop approval.</p>
          </div>
          <span class="badge badge-warning">HITL Backend Gate Active</span>
        </div>

        <div class="grid-2">
          <!-- Left: Generator Form -->
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">1. Generate Compliance Notice</h3>
                <p class="card-subtitle">Powered by IBM watsonx.ai / Granite (or deterministic localized template when API key is unconfigured)</p>
              </div>
            </div>
            <form onsubmit="PennyWise.handleGenerateNotice(event)" class="stack-md">
              <div class="form-group">
                <label class="form-label">Select Supplier</label>
                <select id="notice-supplier-select" class="select" onchange="PennyWise.populateNoticeInvoices()">
                  ${AppState.suppliers.map((s) => `
                    <option value="${escapeHtml(s.supplier_gstin)}" ${s.supplier_gstin === defaultSupplier ? "selected" : ""}>
                      ${escapeHtml(s.supplier_name)} (ITC Risk: ${formatINR(s.potential_itc_exposure)})
                    </option>
                  `).join("")}
                </select>
              </div>
              <div class="grid-2">
                <div class="form-group">
                  <label class="form-label">Select Invoice</label>
                  <select id="notice-invoice-select" class="select"></select>
                </div>
                <div class="form-group">
                  <label class="form-label">Notice Language</label>
                  <select id="notice-lang-select" class="select">
                    <option value="English">English</option>
                    <option value="Bengali">Bengali (বাংলা)</option>
                    <option value="Hindi">Hindi (हिन्दी)</option>
                  </select>
                </div>
              </div>
              <button type="submit" class="btn btn-primary" id="generate-notice-btn">Generate Notice Draft</button>
            </form>
          </div>

          <!-- Right: Approval Workflow & Preview -->
          <div class="card" id="notice-workflow-card">
            ${activeNotice ? this.renderActiveNoticeWorkflow(activeNotice) : `
              <div style="text-align:center;padding:34px 16px;color:var(--pw-text-muted);">
                <strong>No Notice Draft Selected</strong>
                <p style="margin:6px 0 0;">Select a supplier, invoice, and language (English, Bengali, or Hindi) on the left to generate a compliance notice draft.</p>
              </div>
            `}
          </div>
        </div>

        ${activeNotice ? `
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Formal Document Preview (Print / Save as PDF)</h3>
                <p class="card-subtitle">Full localized notice preview with exact invoice figures</p>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button class="btn btn-outline btn-sm" onclick="PennyWise.copyNoticeBody()">Copy Notice</button>
                <button class="btn btn-secondary btn-sm" onclick="window.print()">Download / Print PDF</button>
              </div>
            </div>
            <div id="printable-notice-area" class="notice-sheet">
              <div class="notice-sheet-header">
                <div>
                  <div style="font-size:18px;font-weight:800;color:#0F1E38;">PENNYWISE COMPLIANCE NOTICE</div>
                  <div style="font-size:12px;color:#475569;">Notice ID: ${escapeHtml(activeNotice.notice_id)} · Language: ${escapeHtml(activeNotice.language)}</div>
                </div>
                <div style="text-align:right;font-size:12px;">
                  <div><strong>Status:</strong> ${escapeHtml(activeNotice.approval_status)}</div>
                  <div><strong>Delivery:</strong> ${escapeHtml(activeNotice.delivery_status)}</div>
                </div>
              </div>
              <div style="margin-bottom:14px;font-size:13px;">
                <div><strong>To:</strong> ${escapeHtml(activeNotice.supplier_name)} (GSTIN: ${escapeHtml(activeNotice.supplier_gstin)}) &lt;${escapeHtml(activeNotice.recipient_email || "No email provided")}&gt;</div>
                <div><strong>Subject:</strong> ${escapeHtml(activeNotice.subject)}</div>
                <div><strong>Invoice Ref:</strong> ${escapeHtml(activeNotice.invoice_number)} (${escapeHtml(activeNotice.invoice_date)}) · <strong>Potential ITC at Risk:</strong> ${formatINR(activeNotice.potential_itc_exposure)}</div>
              </div>
              <pre id="notice-preview-pre">${escapeHtml(activeNotice.body)}</pre>
            </div>
          </div>
        ` : ""}

        <!-- Notice History Table -->
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Notice History &amp; Approval Audit</h3>
              <p class="card-subtitle">Every draft, approval, rejection, and simulated/live dispatch is tracked</p>
            </div>
          </div>
          ${AppState.notices.length ? `
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr><th>Notice ID</th><th>Supplier</th><th>Invoice</th><th>Language</th><th>Approval Status</th><th>Delivery Status</th><th>Updated</th></tr>
                </thead>
                <tbody>
                  ${AppState.notices.map((n) => `
                    <tr class="clickable" onclick="AppState.selectedNoticeId='${escapeHtml(n.notice_id)}';PennyWise.renderNoticeCenter()">
                      <td style="font-family:var(--pw-font-mono);font-weight:600;">${escapeHtml(n.notice_id)}</td>
                      <td>${escapeHtml(n.supplier_name)}</td>
                      <td>${escapeHtml(n.invoice_number)}</td>
                      <td>${escapeHtml(n.language)}</td>
                      <td>${statusBadge(n.approval_status)}</td>
                      <td>${statusBadge(n.delivery_status)}</td>
                      <td style="font-size:12px;">${escapeHtml(n.updated_at)}</td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          ` : `<div style="color:var(--pw-text-muted);font-size:13px;">No notices generated in this session yet.</div>`}
        </div>
      </div>
    `;
    this.populateNoticeInvoices(pre ? pre.invoiceNo : null);
    AppState._prefillNotice = null;
  },

  populateNoticeInvoices(preferredInv) {
    const supSelect = document.getElementById("notice-supplier-select");
    const invSelect = document.getElementById("notice-invoice-select");
    if (!supSelect || !invSelect || !AppState.reconciliation) return;
    const gstin = supSelect.value;
    const invs = AppState.reconciliation.records.filter((r) => r.supplier_gstin === gstin);
    invs.sort((a, b) => b.potential_itc_exposure - a.potential_itc_exposure);
    invSelect.innerHTML = invs.map((inv) => `
      <option value="${escapeHtml(inv.invoice_number)}" ${preferredInv === inv.invoice_number ? "selected" : ""}>
        ${escapeHtml(inv.invoice_number)} — ${escapeHtml(inv.match_status)} (${formatINR(inv.potential_itc_exposure)})
      </option>
    `).join("");
  },

  renderActiveNoticeWorkflow(n) {
    const isApproved = n.owner_approved && n.approval_status === "Approved by Business Owner";
    const isRejected = n.approval_status === "Rejected by Owner";
    const isSent = n.workflow_stage === "Delivery Status";
    const stages = [
      { label: "1. Draft Generated", done: true },
      { label: "2. Awaiting Review", done: isApproved || isSent, current: !isApproved && !isRejected },
      { label: "3. Approved by Owner", done: isApproved || isSent, rejected: isRejected },
      { label: "4. Sending Processed", done: isSent },
      { label: "5. Delivery Status", done: isSent },
    ];

    return `
      <div class="stack-md">
        <div class="alert alert-info" style="font-size:12px;">${escapeHtml(n.notice_banner)}</div>

        <div class="stepper">
          ${stages.map((st) => `
            <div class="step-node ${st.rejected ? "rejected" : st.done ? "done" : st.current ? "current" : ""}">
              <span class="step-dot">${st.rejected ? "✕" : st.done ? "✓" : "•"}</span>
              <span>${st.label}</span>
            </div>
          `).join("")}
        </div>

        <div class="grid-2">
          <div class="form-group">
            <label class="form-label">Recipient Email</label>
            <input id="edit-notice-email" class="input" value="${escapeHtml(n.recipient_email)}" ${isRejected || isSent ? "disabled" : ""} />
          </div>
          <div class="form-group">
            <label class="form-label">Subject</label>
            <input id="edit-notice-subject" class="input" value="${escapeHtml(n.subject)}" ${isRejected || isSent ? "disabled" : ""} />
          </div>
        </div>

        <div class="form-group">
          <label class="form-label">Editable Notice Content (${escapeHtml(n.language)})</label>
          <textarea id="edit-notice-body" class="textarea" oninput="document.getElementById('notice-preview-pre').textContent=this.value" ${isRejected || isSent ? "disabled" : ""}>${escapeHtml(n.body)}</textarea>
        </div>

        ${isRejected ? `
          <div class="alert alert-critical"><strong>Workflow Cancelled:</strong> ${escapeHtml(n.rejection_reason || "Rejected by Owner")}. Generate a new notice draft if needed.</div>
        ` : isSent ? `
          <div class="alert ${n.simulated ? "alert-warning" : "alert-good"}">
            <div>
              <strong>${escapeHtml(n.delivery_status)}</strong>
              <div>${escapeHtml(n.delivery_message)}</div>
            </div>
          </div>
        ` : `
          <div style="padding:12px;border-radius:10px;border:1px solid var(--pw-border);background:var(--pw-surface-muted);" class="stack-sm">
            <div style="font-size:12.5px;font-weight:700;">Human-in-the-Loop Owner Verification</div>
            <div class="form-group">
              <label class="form-label">Business Owner / Approver Name</label>
              <input id="hitl-approver-name" class="input" value="${escapeHtml(n.approved_by || AppState.dashboard?.business?.owner_name || "Anirban Chatterjee")}" ${isApproved ? "disabled" : ""} />
            </div>
            <label style="display:flex;align-items:flex-start;gap:8px;font-size:12.5px;cursor:pointer;">
              <input id="hitl-approve-checkbox" type="checkbox" ${isApproved ? "checked disabled" : ""} onchange="PennyWise.syncNoticeButtons()" />
              <span>I, the Business Owner, have reviewed the supplier (${escapeHtml(n.supplier_name)}), invoice (${escapeHtml(n.invoice_number)}), and full notice text above, and explicitly approve sending.</span>
            </label>

            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px;">
              ${!isApproved ? `
                <button id="btn-approve-notice" class="btn btn-secondary" disabled onclick="PennyWise.handleApproveNotice('${escapeHtml(n.notice_id)}')">Approve Notice</button>
                <button class="btn btn-danger" onclick="PennyWise.handleRejectNotice('${escapeHtml(n.notice_id)}')">Reject &amp; Cancel</button>
              ` : `
                <button class="btn btn-primary" onclick="PennyWise.handleSendNotice('${escapeHtml(n.notice_id)}')">Send Notice via send_vendor_notice</button>
                <button class="btn btn-danger btn-sm" onclick="PennyWise.handleRejectNotice('${escapeHtml(n.notice_id)}')">Cancel / Reject</button>
              `}
            </div>
            ${!isApproved ? `<div style="font-size:11.5px;color:var(--pw-text-muted);">Sending remains blocked on both frontend and backend until explicit Owner Approval is completed.</div>` : ""}
          </div>
        `}
      </div>
    `;
  },

  syncNoticeButtons() {
    const cb = document.getElementById("hitl-approve-checkbox");
    const btn = document.getElementById("btn-approve-notice");
    if (cb && btn) btn.disabled = !cb.checked;
  },

  copyNoticeBody() {
    const pre = document.getElementById("notice-preview-pre");
    if (!pre) return;
    navigator.clipboard.writeText(pre.textContent);
    showToast("Notice content copied to clipboard");
  },

  async handleGenerateNotice(evt) {
    evt.preventDefault();
    const btn = document.getElementById("generate-notice-btn");
    btn.disabled = true;
    btn.textContent = "Generating...";
    try {
      const res = await Api.post("/api/notices/generate", {
        supplier_gstin: document.getElementById("notice-supplier-select").value,
        invoice_number: document.getElementById("notice-invoice-select").value,
        language: document.getElementById("notice-lang-select").value,
      });
      AppState.selectedNoticeId = res.notice.notice_id;
      showToast(`Notice generated in ${res.notice.language} (Awaiting Review)`);
      await this.renderNoticeCenter();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Generate Notice Draft";
    }
  },

  async handleApproveNotice(noticeId) {
    try {
      await Api.post(`/api/notices/${encodeURIComponent(noticeId)}/approve`, {
        approved_by: document.getElementById("hitl-approver-name").value,
        approval_confirmed: document.getElementById("hitl-approve-checkbox").checked,
        recipient_email: document.getElementById("edit-notice-email").value,
        subject: document.getElementById("edit-notice-subject").value,
        notice_body: document.getElementById("edit-notice-body").value,
      });
      showToast("Notice approved by Business Owner");
      await this.renderNoticeCenter();
    } catch (err) {
      showToast(err.message, "error");
    }
  },

  async handleRejectNotice(noticeId) {
    try {
      await Api.post(`/api/notices/${encodeURIComponent(noticeId)}/reject`, {
        reason: "Rejected by Business Owner during Notice Center review",
      });
      showToast("Notice rejected — sending workflow cancelled", "warning");
      await this.renderNoticeCenter();
    } catch (err) {
      showToast(err.message, "error");
    }
  },

  async handleSendNotice(noticeId) {
    const notice = AppState.notices.find((n) => n.notice_id === noticeId);
    if (!notice) return;
    this.openConfirmModal(
      "Final Confirmation Before Dispatch",
      `Confirm sending GST notice ${noticeId} to ${notice.supplier_name} (${document.getElementById("edit-notice-email").value}) for invoice ${notice.invoice_number}?`,
      async () => {
        try {
          const res = await Api.post(`/api/notices/${encodeURIComponent(noticeId)}/send`, {
            final_confirmation: true,
            recipient_email: document.getElementById("edit-notice-email").value,
            subject: document.getElementById("edit-notice-subject").value,
            notice_body: document.getElementById("edit-notice-body").value,
          });
          showToast(res.send_result.simulated ? "SIMULATED DEMO – No real notice was sent" : "Notice sent via SMTP", res.send_result.simulated ? "warning" : "success");
          await this.renderNoticeCenter();
        } catch (err) {
          showToast(err.message, "error");
        }
      }
    );
  },

  /* =========================================================================
     7. GST KNOWLEDGE HUB
     ========================================================================= */
  async renderKnowledgeHub(query = "", category = "All") {
    const data = await Api.get(`/api/knowledge?q=${encodeURIComponent(query)}&category=${encodeURIComponent(category)}`);
    AppState.knowledge = data;
    const cats = ["All", ...(data.categories || [])];

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="alert alert-info">
          <div><strong>Professional Disclaimer:</strong> ${escapeHtml(data.disclaimer)}</div>
        </div>

        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:14px;">
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              ${cats.map((c) => `
                <button class="btn btn-sm ${c === category ? "btn-primary" : "btn-outline"}" onclick="PennyWise.renderKnowledgeHub(document.getElementById('kb-search-inp').value,'${escapeHtml(c)}')">${escapeHtml(c)}</button>
              `).join("")}
            </div>
            <div style="display:flex;gap:8px;">
              <input id="kb-search-inp" class="input" style="min-width:240px;" type="search" placeholder="Search GST rules, GSTR-2B, ITC..." value="${escapeHtml(query)}" onkeydown="if(event.key==='Enter') PennyWise.renderKnowledgeHub(this.value,'${escapeHtml(category)}')" />
              <button class="btn btn-primary btn-sm" onclick="PennyWise.renderKnowledgeHub(document.getElementById('kb-search-inp').value,'${escapeHtml(category)}')">Search</button>
            </div>
          </div>

          <div class="grid-2">
            ${data.articles.map((art) => `
              <div class="card" style="padding:16px;">
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
                  <span class="badge badge-info">${escapeHtml(art.category)}</span>
                  <span class="badge ${art.type === "requires_legal_verification" ? "badge-warning" : "badge-neutral"}">${escapeHtml(art.type.replace(/_/g, " "))}</span>
                </div>
                <h4 style="margin:4px 0 6px;font-size:14.5px;">${escapeHtml(art.title)}</h4>
                <p style="margin:0 0 10px;font-size:13px;color:var(--pw-text-secondary);">${escapeHtml(art.content)}</p>
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11.5px;color:var(--pw-text-muted);border-top:1px solid var(--pw-border);padding-top:8px;">
                  <span>Source: ${escapeHtml(art.source)}</span>
                  <button class="btn btn-outline btn-sm" onclick="PennyWise.askCopilotAbout('${escapeHtml(art.title)}')">Ask PennyWise AI</button>
                </div>
              </div>
            `).join("")}
          </div>
        </div>

        <div class="card">
          <h3 class="card-title" style="margin-bottom:12px;">Frequently Asked Questions</h3>
          <div class="stack-sm">
            ${data.faqs.map((f) => `
              <div style="padding:12px;border:1px solid var(--pw-border);border-radius:10px;">
                <strong style="font-size:13.5px;">${escapeHtml(f.q)}</strong>
                <p style="margin:5px 0 0;font-size:13px;color:var(--pw-text-secondary);">${escapeHtml(f.a)}</p>
              </div>
            `).join("")}
          </div>
        </div>
      </div>
    `;
  },

  askCopilotAbout(topic) {
    this.navigate("copilot");
    setTimeout(() => this.sendCopilotMessage(`Explain ${topic}`), 120);
  },

  /* =========================================================================
     8. ACTIVITY & AUDIT LOGS
     ========================================================================= */
  async renderAuditLogs(category = "all", status = "all") {
    const data = await Api.get(`/api/audit-logs?category=${encodeURIComponent(category)}&status=${encodeURIComponent(status)}`);
    AppState.logs = data.logs || [];
    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="hero-banner">
          <div>
            <h2>Activity &amp; Compliance Audit Logs</h2>
            <p>Transparent chronological trail of reconciliations, e-way checks, notice approvals, and tool errors. Credentials are never logged.</p>
          </div>
          <div style="display:flex;gap:8px;">
            <select class="select" style="width:auto;" onchange="PennyWise.renderAuditLogs(this.value,'${escapeHtml(status)}')">
              ${["all", "reconciliation", "eway", "notice", "copilot", "system"].map((c) => `<option value="${c}" ${c === category ? "selected" : ""}>Category: ${c}</option>`).join("")}
            </select>
            <select class="select" style="width:auto;" onchange="PennyWise.renderAuditLogs('${escapeHtml(category)}',this.value)">
              ${["all", "Success", "Simulated", "Blocked", "Cancelled", "Error"].map((s) => `<option value="${s}" ${s === status ? "selected" : ""}>Status: ${s}</option>`).join("")}
            </select>
          </div>
        </div>

        <div class="card">
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr><th>Timestamp</th><th>Action</th><th>User</th><th>Tool Name</th><th>Status</th><th>Approval</th><th>Details</th></tr>
              </thead>
              <tbody>
                ${AppState.logs.map((l) => `
                  <tr>
                    <td style="font-size:12px;white-space:nowrap;">${escapeHtml(l.timestamp)}</td>
                    <td><strong>${escapeHtml(l.action)}</strong></td>
                    <td>${escapeHtml(l.user)}</td>
                    <td style="font-family:var(--pw-font-mono);font-size:12px;">${escapeHtml(l.tool_name)}</td>
                    <td>${statusBadge(l.execution_status)}</td>
                    <td>${escapeHtml(l.approval_status)}</td>
                    <td style="font-size:12px;color:var(--pw-text-secondary);max-width:280px;">${escapeHtml(l.details)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  },

  /* =========================================================================
     9. SETTINGS
     ========================================================================= */
  async renderSettings() {
    const data = await Api.get("/api/settings");
    AppState.settings = data;
    const bp = data.business_profile;
    const prefs = data.preferences;
    const wxo = data.wxo_connection || {};
    const gr = data.integrations?.granite || {};
    const smtp = data.integrations?.smtp || {};

    const root = document.getElementById("page-root");
    root.innerHTML = `
      <div class="stack-lg">
        <div class="grid-2">
          <div class="card">
            <div class="card-header">
              <div><h3 class="card-title">Business Profile &amp; Preferences</h3><p class="card-subtitle">Active workspace profile (demo defaults shown when in Demo Mode)</p></div>
            </div>
            <form onsubmit="PennyWise.saveSettings(event)" class="stack-md">
              <div class="form-group"><label class="form-label">Business Name</label><input id="set-biz-name" class="input" value="${escapeHtml(bp.name)}" /></div>
              <div class="grid-2">
                <div class="form-group"><label class="form-label">GSTIN</label><input id="set-biz-gstin" class="input" value="${escapeHtml(bp.gstin)}" /></div>
                <div class="form-group"><label class="form-label">State</label><input id="set-biz-state" class="input" value="${escapeHtml(bp.state)}" /></div>
              </div>
              <div class="grid-2">
                <div class="form-group"><label class="form-label">Owner Name</label><input id="set-owner-name" class="input" value="${escapeHtml(bp.owner_name)}" /></div>
                <div class="form-group"><label class="form-label">Preferred Notice Language</label>
                  <select id="set-lang" class="select">
                    ${["English", "Bengali", "Hindi"].map((l) => `<option value="${l}" ${prefs.preferred_language === l ? "selected" : ""}>${l}</option>`).join("")}
                  </select>
                </div>
              </div>
              <label style="display:flex;align-items:center;gap:8px;font-size:13px;"><input id="set-notif" type="checkbox" ${prefs.notifications_enabled ? "checked" : ""} /> Enable compliance alert notifications</label>
              <label style="display:flex;align-items:center;gap:8px;font-size:13px;"><input id="set-eway-alert" type="checkbox" ${prefs.eway_expiry_alerts ? "checked" : ""} /> Enable e-way bill expiry warnings</label>
              <button type="submit" class="btn btn-primary">Save Settings</button>
            </form>
          </div>

          <div class="card">
            <div class="card-header">
              <div><h3 class="card-title">IBM AI Integration Status</h3><p class="card-subtitle">Environment-configured only — API keys &amp; tokens are never displayed</p></div>
            </div>
            <div class="stack-md">
              <div style="padding:12px;border:1px solid var(--pw-border);border-radius:10px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong>IBM watsonx Orchestrate</strong>
                  ${statusBadge(wxo.connected ? "Connected" : wxo.status || "Requires Configuration")}
                </div>
                <div style="font-size:12px;color:var(--pw-text-muted);margin-top:5px;">Host: ${escapeHtml(wxo.url_host || "Not set")} · CLI Env: ${escapeHtml(wxo.active_cli_env || "None")}</div>
                <div style="font-size:12px;margin-top:5px;">${escapeHtml(wxo.message || "")}</div>
              </div>

              <div style="padding:12px;border:1px solid var(--pw-border);border-radius:10px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong>IBM watsonx.ai / Granite</strong>
                  ${statusBadge(gr.configured ? "Connected" : "Requires Configuration")}
                </div>
                <div style="font-size:12px;color:var(--pw-text-muted);margin-top:5px;">Model: ${escapeHtml(gr.model_id || "ibm/granite-3-8b-instruct")}</div>
              </div>

              <div style="padding:12px;border:1px solid var(--pw-border);border-radius:10px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                  <strong>Notice Dispatch (SMTP)</strong>
                  ${statusBadge(smtp.configured ? "Live SMTP" : "Simulated Demo")}
                </div>
                <div style="font-size:12px;color:var(--pw-text-muted);margin-top:5px;">${smtp.configured ? "Configured via environment variables." : "Operates in SIMULATED DEMO mode until SMTP_* env vars are set."}</div>
              </div>

              <div class="alert alert-info" style="font-size:12px;">
                <div><strong>Data Privacy &amp; Security:</strong> All IBM credentials stay strictly on the Flask backend via <code>.env</code>. Uploaded CSVs are processed in memory and never sent to third-party ad networks.</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
  },

  async saveSettings(evt) {
    evt.preventDefault();
    try {
      await Api.post("/api/settings", {
        business_profile: {
          name: document.getElementById("set-biz-name").value,
          gstin: document.getElementById("set-biz-gstin").value,
          state: document.getElementById("set-biz-state").value,
          owner_name: document.getElementById("set-owner-name").value,
        },
        preferences: {
          preferred_language: document.getElementById("set-lang").value,
          notifications_enabled: document.getElementById("set-notif").checked,
          eway_expiry_alerts: document.getElementById("set-eway-alert").checked,
        },
      });
      showToast("Settings saved");
      await this.renderOverview();
    } catch (err) {
      showToast(err.message, "error");
    }
  },

  /* =========================================================================
     GLOBAL SEARCH, MODALS, DRAWERS, EXPLORE DEMO TOUR
     ========================================================================= */
  bindGlobalSearch() {
    const inp = document.getElementById("global-search-input");
    const dd = document.getElementById("global-search-dropdown");
    let timer = null;
    inp.addEventListener("input", () => {
      clearTimeout(timer);
      const q = inp.value.trim();
      if (!q) { dd.classList.remove("open"); dd.innerHTML = ""; return; }
      timer = setTimeout(async () => {
        try {
          const res = await Api.get(`/api/search?q=${encodeURIComponent(q)}`);
          if (!res.results.length) {
            dd.innerHTML = `<div class="search-result-item"><span style="color:var(--pw-text-muted);">No matching records found.</span></div>`;
          } else {
            dd.innerHTML = res.results.map((r) => `
              <div class="search-result-item" onclick="document.getElementById('global-search-dropdown').classList.remove('open');PennyWise.navigate('${escapeHtml(r.route)}')">
                <div>
                  <strong style="font-size:13px;">${escapeHtml(r.title)}</strong>
                  <div style="font-size:11.5px;color:var(--pw-text-muted);">${escapeHtml(r.subtitle)}</div>
                </div>
                <span class="badge badge-neutral">${escapeHtml(r.type)}</span>
              </div>
            `).join("");
          }
          dd.classList.add("open");
        } catch (_) {}
      }, 200);
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".topbar-search")) dd.classList.remove("open");
    });
  },

  openDemoTour() {
    const modal = document.getElementById("app-modal-content");
    modal.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <div>
          <h3 style="margin:0;">Explore Demo — Evaluator Walkthrough</h3>
          <p style="margin:3px 0 0;font-size:12.5px;color:var(--pw-text-muted);">7-step guided tour using synthetic MSME demo data (Maa Tara Precision Works)</p>
        </div>
        <button class="btn btn-outline btn-sm" onclick="PennyWise.closeModal()">Close</button>
      </div>
      <div class="stack-sm">
        ${DEMO_WALKTHROUGH_STEPS.map((st) => `
          <div style="padding:12px;border:1px solid var(--pw-border);border-radius:10px;display:flex;justify-content:space-between;align-items:center;gap:12px;">
            <div>
              <strong style="font-size:13px;">Step ${st.step}: ${escapeHtml(st.title)}</strong>
              <div style="font-size:12px;color:var(--pw-text-muted);margin-top:2px;">${escapeHtml(st.description)}</div>
            </div>
            <button class="btn btn-primary btn-sm" onclick="PennyWise.closeModal();PennyWise.navigate('${st.route}')">Go</button>
          </div>
        `).join("")}
      </div>
    `;
    document.getElementById("app-modal").classList.add("open");
  },

  openNotificationsModal() {
    const recs = AppState.dashboard?.recommendations || [];
    const modal = document.getElementById("app-modal-content");
    modal.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <h3 style="margin:0;">Compliance Notifications</h3>
        <button class="btn btn-outline btn-sm" onclick="PennyWise.closeModal()">Close</button>
      </div>
      <div class="stack-sm">
        ${recs.length ? recs.map((r) => `
          <div class="alert alert-${r.priority === "critical" ? "critical" : "warning"}" style="justify-content:space-between;align-items:center;">
            <div><strong>${escapeHtml(r.title)}</strong><div style="font-size:12px;">${escapeHtml(r.detail)}</div></div>
            <button class="btn btn-outline btn-sm" onclick="PennyWise.closeModal();PennyWise.navigate('${r.action_route}')">View</button>
          </div>
        `).join("") : `<div>No active compliance alerts.</div>`}
      </div>
    `;
    document.getElementById("app-modal").classList.add("open");
  },

  openConfirmModal(title, message, onConfirm) {
    const modal = document.getElementById("app-modal-content");
    modal.innerHTML = `
      <h3 style="margin:0 0 8px;">${escapeHtml(title)}</h3>
      <p style="margin:0 0 18px;color:var(--pw-text-secondary);">${escapeHtml(message)}</p>
      <div style="display:flex;justify-content:flex-end;gap:10px;">
        <button class="btn btn-outline" onclick="PennyWise.closeModal()">Cancel</button>
        <button id="modal-confirm-btn" class="btn btn-primary">Confirm &amp; Proceed</button>
      </div>
    `;
    document.getElementById("modal-confirm-btn").onclick = async () => {
      this.closeModal();
      await onConfirm();
    };
    document.getElementById("app-modal").classList.add("open");
  },

  closeModal() { document.getElementById("app-modal").classList.remove("open"); },
  closeDrawer() { document.getElementById("detail-drawer").classList.remove("open"); },
};

document.addEventListener("DOMContentLoaded", () => PennyWise.init());
