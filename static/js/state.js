/* Frontend Application State & Evaluator Demo Walkthrough */

const AppState = {
  route: "overview",
  demoMode: true,
  copilotMode: "demo", // "live" (IBM watsonx Orchestrate) or "demo"
  health: null,
  dashboard: null,
  reconciliation: null,
  reconFilters: {
    status: "All",
    search: "",
    sortKey: "potential_itc_exposure",
    sortDir: "desc",
    page: 1,
    pageSize: 8,
  },
  suppliers: [],
  ewayData: null,
  notices: [],
  selectedNoticeId: null,
  knowledge: null,
  logs: [],
  settings: null,
  chatConversations: [
    {
      id: "conv-1",
      title: "GST Compliance Session",
      threadId: null,
      messages: [
        {
          role: "assistant",
          content: "Hello! I'm PennyWise, your AI-powered GST compliance assistant.\n\nI can help you reconcile invoices, identify ITC exposure, check e-way bill information and prepare supplier notices.",
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          mode: "system",
          widgets: [],
        },
      ],
    },
  ],
  activeConversationId: "conv-1",
};

const DEMO_WALKTHROUGH_STEPS = [
  {
    step: 1,
    title: "Executive Overview & ₹23,400 ITC Exposure",
    description: "Inspect the four compliance KPIs, supplier exposure chart, and PennyWise Intelligence recommendations computed deterministically from synthetic demo data.",
    route: "overview",
  },
  {
    step: 2,
    title: "Invoice Reconciliation Center",
    description: "Review exact matches, 1 typo-based fuzzy match, 1 duplicate, 1 tax mismatch, and 2 invoices missing from GSTR-2B. Click any row to inspect details.",
    route: "reconciliation",
  },
  {
    step: 3,
    title: "Supplier Intelligence",
    description: "Identify high-risk vendors ranked by ITC exposure and click a supplier to view invoice history and follow-up status.",
    route: "suppliers",
  },
  {
    step: 4,
    title: "AI Copilot (IBM watsonx Orchestrate)",
    description: "Ask GST compliance questions using suggested prompts. Switch between Live IBM Agent mode and Demo Copilot mode.",
    route: "copilot",
  },
  {
    step: 5,
    title: "Generate Supplier Notice in Bengali",
    description: "Open Notice Center, choose a high-risk supplier and missing invoice, select Bengali, and generate an editable localized notice.",
    route: "notices",
  },
  {
    step: 6,
    title: "Human-in-the-Loop (HITL) Owner Approval",
    description: "Demonstrate that sending is blocked until the business owner explicitly checks confirmation and clicks Approve before send_vendor_notice runs.",
    route: "notices",
  },
  {
    step: 7,
    title: "Activity & Audit Logs + Architecture",
    description: "Inspect the transparent audit trail of every tool execution, approval decision, and simulated send—with zero exposed credentials.",
    route: "logs",
  },
];
