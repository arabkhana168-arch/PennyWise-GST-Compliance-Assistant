"""Verified IBM watsonx Orchestrate Client Wrapper (ADK 2.20.0)."""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from ibm_watsonx_orchestrate_clients.agents.agent_client import AgentClient
from ibm_watsonx_orchestrate_clients.chat.run_client import RunClient
from ibm_watsonx_orchestrate_clients.common.base_client import (
    ClientAPIException,
    format_client_api_error,
)
from ibm_watsonx_orchestrate_clients.common.utils import (
    check_token_validity,
    is_local_dev,
)
from ibm_watsonx_orchestrate_clients.threads.threads_client import ThreadsClient

from config import settings
from tools.eway_bill import check_eway_bill, list_demo_eway_bills
from tools.knowledge_base import search_gst_knowledge_base

logger = logging.getLogger(__name__)


def _read_cached_adk_token(active_env: str) -> Optional[str]:
    """Read cached ADK bearer token if valid and non-expired."""
    if not active_env:
        return None
    cred_file = Path.home() / ".cache" / "orchestrate" / "credentials.yaml"
    if not cred_file.exists():
        return None
    try:
        with cred_file.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        token = ((data.get("auth") or {}).get(active_env) or {}).get("wxo_mcsp_token")
        if token and check_token_validity(token):
            return token
    except Exception:
        return None
    return None


def _extract_assistant_text(messages: List[Dict[str, Any]]) -> str:
    """Extract readable assistant reply from WXO ThreadsClient message payload."""
    for msg in reversed(messages):
        if not isinstance(msg, dict) or msg.get("role") != "assistant":
            continue
        content = msg.get("content", "")
        if isinstance(content, str) and content.strip():
            return content.strip()
        if isinstance(content, list):
            parts: List[str] = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("text"):
                        parts.append(str(item["text"]))
                    elif item.get("response_type") == "text" and item.get("value"):
                        parts.append(str(item["value"]))
            if parts:
                return "\n".join(parts).strip()
    return ""


class OrchestrateService:
    """Manages live IBM watsonx Orchestrate connections and honest status checks."""

    def _build_clients(
        self,
    ) -> Tuple[Optional[AgentClient], Optional[RunClient], Optional[ThreadsClient], Optional[str]]:
        url = settings.wxo_url
        if not url:
            return None, None, None, (
                "IBM watsonx Orchestrate URL (WXO_URL) is not configured. "
                "Add WXO_URL and WXO_API_KEY in .env or activate an environment with `orchestrate env activate`."
            )

        local = is_local_dev(url)
        authenticator = None
        bearer_token = None

        if settings.wxo_bearer_token:
            bearer_token = settings.wxo_bearer_token
        elif settings.wxo_api_key:
            authenticator = IAMAuthenticator(apikey=settings.wxo_api_key)
        else:
            cached = _read_cached_adk_token(settings.wxo_active_env)
            if cached:
                bearer_token = cached
            elif not local:
                return None, None, None, (
                    f"IBM watsonx Orchestrate credentials are missing or the CLI token for "
                    f"'{settings.wxo_active_env or 'myenv'}' has expired. Set WXO_API_KEY / WXO_BEARER_TOKEN "
                    f"in .env or run `orchestrate env activate {settings.wxo_active_env or 'myenv'}`."
                )

        kwargs: Dict[str, Any] = {
            "base_url": url,
            "is_local": local,
        }
        if bearer_token:
            kwargs["api_key"] = bearer_token
        if authenticator:
            kwargs["authenticator"] = authenticator

        return AgentClient(**kwargs), RunClient(**kwargs), ThreadsClient(**kwargs), None

    def get_connection_status(self) -> Dict[str, Any]:
        """Return honest live connection state without exposing credentials."""
        agent_client, _, _, err = self._build_clients()
        if err:
            return {
                "connected": False,
                "status": "Requires Configuration",
                "message": err,
                "url_host": settings.wxo_url.split("//")[-1].split("/")[0] if settings.wxo_url else None,
                "active_cli_env": settings.wxo_active_env or None,
                "agent_id": settings.wxo_agent_id or None,
                "agent_name": settings.wxo_agent_name,
            }

        try:
            agents = agent_client.get() if agent_client else []
            agent_list = agents if isinstance(agents, list) else agents.get("data", []) if isinstance(agents, dict) else []
            resolved_id = settings.wxo_agent_id
            resolved_name = settings.wxo_agent_name
            if not resolved_id and agent_list:
                for ag in agent_list:
                    if isinstance(ag, dict) and (
                        ag.get("name", "").lower() == settings.wxo_agent_name.lower()
                        or ag.get("display_name", "").lower() == settings.wxo_agent_name.lower()
                    ):
                        resolved_id = ag.get("id")
                        resolved_name = ag.get("display_name") or ag.get("name")
                        break
            return {
                "connected": True,
                "status": "Connected",
                "message": "Connected to IBM watsonx Orchestrate instance.",
                "url_host": settings.wxo_url.split("//")[-1].split("/")[0],
                "active_cli_env": settings.wxo_active_env or None,
                "agent_id": resolved_id or None,
                "agent_name": resolved_name,
                "agents_found": len(agent_list),
            }
        except ClientAPIException as exc:
            return {
                "connected": False,
                "status": "Connection Error",
                "message": f"IBM watsonx Orchestrate API error: {format_client_api_error(exc)}",
                "url_host": settings.wxo_url.split("//")[-1].split("/")[0] if settings.wxo_url else None,
                "active_cli_env": settings.wxo_active_env or None,
            }
        except Exception as exc:
            return {
                "connected": False,
                "status": "Offline",
                "message": f"Unable to reach IBM watsonx Orchestrate: {exc}",
                "url_host": settings.wxo_url.split("//")[-1].split("/")[0] if settings.wxo_url else None,
                "active_cli_env": settings.wxo_active_env or None,
            }

    def send_live_message(
        self,
        message: str,
        thread_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send a real message to IBM watsonx Orchestrate using verified RunClient + ThreadsClient."""
        agent_client, run_client, threads_client, err = self._build_clients()
        if err or not run_client or not threads_client:
            return {
                "ok": False,
                "mode": "live",
                "error": err or "IBM watsonx Orchestrate client could not be initialized.",
                "requires_configuration": True,
            }

        agent_id = settings.wxo_agent_id
        if not agent_id and agent_client:
            try:
                agents = agent_client.get()
                agent_list = agents if isinstance(agents, list) else agents.get("data", []) if isinstance(agents, dict) else []
                for ag in agent_list:
                    if isinstance(ag, dict) and (
                        ag.get("name", "").lower() == settings.wxo_agent_name.lower()
                        or ag.get("display_name", "").lower() == settings.wxo_agent_name.lower()
                    ):
                        agent_id = ag.get("id")
                        break
            except Exception as exc:
                return {
                    "ok": False,
                    "mode": "live",
                    "error": f"Failed to look up Orchestrate agent '{settings.wxo_agent_name}': {exc}",
                    "requires_configuration": True,
                }

        if not agent_id:
            return {
                "ok": False,
                "mode": "live",
                "error": (
                    f"No IBM watsonx Orchestrate agent ID found for '{settings.wxo_agent_name}'. "
                    "Set WXO_AGENT_ID in .env or deploy the PennyWise agent to your Orchestrate instance."
                ),
                "requires_configuration": True,
            }

        try:
            run_resp = run_client.create_run(
                message=message,
                agent_id=agent_id,
                thread_id=thread_id or None,
            )
            new_thread_id = run_resp.get("thread_id") or thread_id
            run_id = run_resp.get("run_id")
            if not run_id:
                return {
                    "ok": False,
                    "mode": "live",
                    "error": "IBM watsonx Orchestrate did not return a run_id.",
                }

            run_status = run_client.wait_for_run_completion(run_id, poll_interval=1, max_retries=60)
            if str(run_status.get("status", "")).lower() == "failed":
                return {
                    "ok": False,
                    "mode": "live",
                    "thread_id": new_thread_id,
                    "error": run_status.get("error") or "IBM watsonx Orchestrate run failed.",
                }

            msgs_resp = threads_client.get_thread_messages(new_thread_id)
            if isinstance(msgs_resp, list):
                messages = msgs_resp
            elif isinstance(msgs_resp, dict) and "data" in msgs_resp:
                messages = msgs_resp["data"]
            else:
                messages = []

            reply_text = _extract_assistant_text(messages)
            return {
                "ok": True,
                "mode": "live",
                "thread_id": new_thread_id,
                "run_id": run_id,
                "reply": reply_text or "Agent completed run without text output.",
                "widgets": [],
            }
        except ClientAPIException as exc:
            return {
                "ok": False,
                "mode": "live",
                "error": f"IBM watsonx Orchestrate request failed: {format_client_api_error(exc)}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "mode": "live",
                "error": f"IBM watsonx Orchestrate connection error: {exc}",
            }

    def run_demo_copilot_turn(
        self,
        message: str,
        reconciliation_data: Dict[str, Any],
        thread_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Deterministic Demo Copilot grounded strictly in actual Python tool outputs.
        Clearly labeled as Demo Mode (never masquerading as live IBM Orchestrate).
        """
        q = (message or "").strip().lower()
        summary = reconciliation_data.get("summary", {})
        records = reconciliation_data.get("records", [])
        suppliers = reconciliation_data.get("suppliers", [])
        dataset_label = "Synthetic Demo Dataset" if summary.get("is_demo") else "Uploaded CSV Dataset"

        widgets: List[Dict[str, Any]] = []
        reply_lines: List[str] = []

        if "e-way" in q or "eway" in q or "ewb" in q:
            ewb_data = list_demo_eway_bills()
            ewb_rows = ewb_data.get("records", [])
            expired = [r for r in ewb_rows if r["validation_status"] == "Expired"]
            exp_soon = [r for r in ewb_rows if r["validation_status"] == "Expiring Soon"]
            unverified = [r for r in ewb_rows if r["validation_status"] == "Requires Verification"]
            reply_lines.append(
                f"Checked **{len(ewb_rows)} E-Way Bill records** using the deterministic `check_eway_bill` Python tool ({dataset_label}):"
            )
            reply_lines.append(
                f"- **Expired:** {len(expired)} | **Expiring Soon:** {len(exp_soon)} | **Requires Verification:** {len(unverified)}"
            )
            widgets.append({
                "type": "warning",
                "title": "E-Way Bill Portal Verification Required",
                "body": ewb_data.get("legal_notice"),
            })
            widgets.append({
                "type": "table",
                "title": "E-Way Bill Monitor Snapshot",
                "columns": ["EWB #", "Invoice", "Supplier", "Value", "Status"],
                "rows": [
                    [
                        r["ewb_number"],
                        r["invoice_number"],
                        r["supplier_name"],
                        f"₹{float(r['goods_value']):,.0f}" if r.get("goods_value") else "N/A",
                        r["validation_status"],
                    ]
                    for r in ewb_rows
                ],
            })
        elif "notice" in q or "draft" in q or "vendor" in q or "supplier" in q and ("send" in q or "follow" in q):
            risky = [s for s in suppliers if s["potential_itc_exposure"] > 0]
            top = risky[0] if risky else (suppliers[0] if suppliers else None)
            if top:
                reply_lines.append(
                    f"Prepared a **Supplier Notice recommendation** for **{top['supplier_name']}** "
                    f"(GSTIN: `{top['supplier_gstin']}`), who carries **₹{top['potential_itc_exposure']:,.0f}** in potential ITC exposure."
                )
                reply_lines.append(
                    "Open the **Notice Center** to generate the localized English, Bengali, or Hindi notice and complete mandatory Business Owner approval before sending."
                )
                widgets.append({
                    "type": "supplier_card",
                    "supplier_name": top["supplier_name"],
                    "supplier_gstin": top["supplier_gstin"],
                    "exposure": top["potential_itc_exposure"],
                    "missing_count": top["missing_count"],
                    "mismatches": top["mismatches"],
                    "recommended_action": top["recommended_action"],
                })
                widgets.append({
                    "type": "notice_preview",
                    "supplier_name": top["supplier_name"],
                    "invoice_number": top["issues"][0]["invoice_number"] if top.get("issues") else "N/A",
                    "status": "Requires Owner Approval in Notice Center",
                })
            else:
                reply_lines.append("No suppliers currently show ITC exposure requiring a compliance notice.")
        elif "missing" in q:
            missing = [r for r in records if r["match_status"] == "Missing"]
            total_missing_itc = sum(r["potential_itc_exposure"] for r in missing)
            reply_lines.append(
                f"Found **{len(missing)} invoice(s) missing from GSTR-2B** in the {dataset_label}, representing **₹{total_missing_itc:,.0f}** in potential ITC exposure."
            )
            if missing:
                widgets.append({
                    "type": "table",
                    "title": "Invoices Missing from GSTR-2B",
                    "columns": ["Supplier", "Invoice #", "Date", "Books GST", "ITC Exposure"],
                    "rows": [
                        [
                            r["supplier_name"],
                            r["invoice_number"],
                            r["invoice_date"],
                            f"₹{r['books_gst']:,.0f}",
                            f"₹{r['potential_itc_exposure']:,.0f}",
                        ]
                        for r in missing
                    ],
                })
        elif "gstr-2b" in q or "gstr2b" in q or "explain" in q or "itc" in q and "what" in q:
            kb_res = search_gst_knowledge_base(query=message)
            art = kb_res["articles"][0] if kb_res.get("articles") else None
            if art:
                reply_lines.append(f"**{art['title']}**")
                reply_lines.append(art["content"])
                widgets.append({
                    "type": "gst_explanation",
                    "title": art["title"],
                    "source": art["source"],
                    "disclaimer": kb_res["disclaimer"],
                })
            else:
                reply_lines.append(
                    "GSTR-2B is an auto-drafted static monthly ITC statement generated from supplier GSTR-1/IFF filings. "
                    "Verify provisions on gst.gov.in or consult a Chartered Accountant."
                )
        else:
            # Purchase register analysis / ITC at risk summary
            itc_risk = summary.get("potential_itc_at_risk", 0)
            total_rec = summary.get("total_records", 0)
            reply_lines.append(
                f"Completed deterministic analysis of **{total_rec} purchase register invoices** ({dataset_label}). "
                f"Total potential ITC at risk is **₹{itc_risk:,.0f}**."
            )
            widgets.append({
                "type": "financial_summary",
                "title": f"Reconciliation Summary ({dataset_label})",
                "metrics": [
                    {"label": "Potential ITC at Risk", "value": f"₹{itc_risk:,.0f}", "tone": "critical" if itc_risk > 0 else "good"},
                    {"label": "Exact Matches", "value": str(summary.get("exact_matches", 0)), "tone": "good"},
                    {"label": "Fuzzy (Typo) Matches", "value": str(summary.get("fuzzy_matches", 0)), "tone": "info"},
                    {"label": "Duplicates", "value": str(summary.get("duplicate_invoices", 0)), "tone": "warning"},
                    {"label": "Value Mismatches", "value": str(summary.get("value_mismatches", 0)), "tone": "warning"},
                    {"label": "Missing in GSTR-2B", "value": str(summary.get("missing_invoices", 0)), "tone": "critical"},
                ],
            })
            exceptions = [r for r in records if r["match_status"] != "Matched"]
            if exceptions:
                widgets.append({
                    "type": "table",
                    "title": "Flagged Reconciliation Exceptions",
                    "columns": ["Supplier", "Invoice #", "Status", "ITC at Risk", "Recommended Action"],
                    "rows": [
                        [
                            r["supplier_name"],
                            r["invoice_number"],
                            r["match_status"],
                            f"₹{r['potential_itc_exposure']:,.0f}",
                            r["recommended_action"],
                        ]
                        for r in exceptions
                    ],
                })

        return {
            "ok": True,
            "mode": "demo",
            "thread_id": thread_id or "demo-thread-01",
            "reply": "\n\n".join(reply_lines),
            "widgets": widgets,
            "tool_badge": "Demo Copilot · Grounded in Deterministic Python Tools",
        }


orchestrate_service = OrchestrateService()
