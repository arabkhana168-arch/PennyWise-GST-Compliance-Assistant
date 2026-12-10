"""PennyWise Flask Application — Agentic AI GST Compliance & ITC Protection Platform."""

import csv
import io
from datetime import datetime, timezone, timedelta
from flask import Flask, Response, jsonify, render_template, request

from config import DATA_DIR, settings
from services.audit_logger import audit_logger
from services.granite_notice import generate_supplier_notice
from services.orchestrate_client import orchestrate_service
from services.state_store import state_store
from tools.eway_bill import check_eway_bill, list_demo_eway_bills
from tools.knowledge_base import search_gst_knowledge_base
from tools.reconciliation import (
    CSVValidationError,
    EXPECTED_CSV_SCHEMA,
    reconcile_csv_contents,
    reconcile_demo_dataset,
)
from tools.vendor_notice import ApprovalRequiredError, send_vendor_notice

IST = timezone(timedelta(hours=5, minutes=30))


def _build_ai_recommendations(recon: dict, ewb_data: dict) -> list:
    """Derive PennyWise Intelligence recommendations strictly from actual available tool data."""
    recs = []
    summary = recon.get("summary", {})
    records = recon.get("records", [])
    suppliers = recon.get("suppliers", [])
    ewb_records = ewb_data.get("records", [])

    missing = [r for r in records if r["match_status"] == "Missing"]
    if missing:
        missing_amt = sum(r["potential_itc_exposure"] for r in missing)
        top_sup = ", ".join(sorted({r["supplier_name"] for r in missing}))
        recs.append({
            "priority": "critical",
            "title": f"Hold ₹{missing_amt:,.0f} ITC on {len(missing)} Missing Invoice(s)",
            "detail": f"Invoices from {top_sup} are absent in GSTR-2B. Issue supplier notices in Notice Center before filing GSTR-3B.",
            "action_label": "Open Notice Center",
            "action_route": "notices",
        })

    dups = [r for r in records if r["match_status"] == "Duplicate"]
    if dups:
        dup_amt = sum(r["potential_itc_exposure"] for r in dups)
        recs.append({
            "priority": "warning",
            "title": f"Reverse ₹{dup_amt:,.0f} Duplicate Purchase Entry",
            "detail": f"{len(dups)} duplicate invoice entry detected ({dups[0]['invoice_number']} - {dups[0]['supplier_name']}). Remove duplicate before ITC claim.",
            "action_label": "Inspect Reconciliation",
            "action_route": "reconciliation",
        })

    mismatches = [r for r in records if r["match_status"] == "Value Mismatch"]
    if mismatches:
        mm_amt = sum(r["potential_itc_exposure"] for r in mismatches)
        recs.append({
            "priority": "warning",
            "title": f"Resolve ₹{mm_amt:,.0f} Tax Mismatch",
            "detail": f"{mismatches[0]['supplier_name']} ({mismatches[0]['invoice_number']}) shows higher GST in Books than GSTR-2B.",
            "action_label": "Review Mismatch",
            "action_route": "reconciliation",
        })

    fuzzy = [r for r in records if r["match_status"] == "Fuzzy Matched"]
    if fuzzy:
        recs.append({
            "priority": "info",
            "title": f"Verify {len(fuzzy)} Typo-Based Invoice Match",
            "detail": f"Books invoice {fuzzy[0]['invoice_number']} matched GSTR-2B {fuzzy[0]['gstr2b_invoice_number']} with identical tax (₹{fuzzy[0]['books_gst']:,.0f}). Align invoice numbering.",
            "action_label": "Verify Match",
            "action_route": "reconciliation",
        })

    expired_ewb = [e for e in ewb_records if e.get("validation_status") in ("Expired", "Expiring Soon")]
    if expired_ewb:
        recs.append({
            "priority": "warning",
            "title": f"Review {len(expired_ewb)} E-Way Bill Expiry Alert(s)",
            "detail": "Expired or expiring e-way bills detected. Verify transit status and NIC portal rules on ewaybillgst.gov.in.",
            "action_label": "Open E-Way Monitor",
            "action_route": "eway",
        })

    if not recs and summary.get("total_records", 0) > 0:
        recs.append({
            "priority": "good",
            "title": "All Reconciled Invoices Clean",
            "detail": f"All {summary['total_records']} invoices match GSTR-2B with ₹0 ITC exposure.",
            "action_label": "View Ledger",
            "action_route": "reconciliation",
        })

    return recs


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload limit

    # Seed initial transparent system log if empty
    if not audit_logger.list_entries(limit=1):
        audit_logger.log(
            action="Loaded synthetic MSME demo dataset (Maa Tara Precision Works)",
            tool_name="reconcile_gst_invoices",
            execution_status="Success",
            user="System",
            approval_status="N/A",
            details="Deterministic reconciliation computed ₹23,400 potential ITC exposure across 10 demo invoices.",
            category="reconciliation",
        )

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/api/health", methods=["GET"])
    def health():
        wxo_status = orchestrate_service.get_connection_status()
        return jsonify({
            "ok": True,
            "timestamp": datetime.now(IST).isoformat(),
            "status": settings.public_status(),
            "wxo_connection": wxo_status,
            "demo_mode": state_store.demo_mode,
        })

    @app.route("/api/dashboard", methods=["GET"])
    def dashboard():
        recon = state_store.reconciliation
        ewb = list_demo_eway_bills()
        notices = state_store.list_notices()
        logs = audit_logger.list_entries(limit=8)
        recs = _build_ai_recommendations(recon, ewb)
        return jsonify({
            "ok": True,
            "demo_mode": state_store.demo_mode,
            "business": state_store.business_profile,
            "summary": recon["summary"],
            "suppliers": recon["suppliers"],
            "records": recon["records"],
            "eway_summary": {
                "total": len(ewb["records"]),
                "expired": sum(1 for r in ewb["records"] if r["validation_status"] == "Expired"),
                "expiring_soon": sum(1 for r in ewb["records"] if r["validation_status"] == "Expiring Soon"),
                "requires_verification": sum(1 for r in ewb["records"] if r["validation_status"] == "Requires Verification"),
                "valid": sum(1 for r in ewb["records"] if r["validation_status"] == "Valid"),
            },
            "notices_count": len(notices),
            "recommendations": recs,
            "recent_activity": logs,
        })

    @app.route("/api/reconciliation", methods=["GET"])
    def get_reconciliation():
        return jsonify({"ok": True, **state_store.reconciliation})

    @app.route("/api/reconciliation/demo", methods=["POST"])
    def run_demo_reconciliation():
        result = reconcile_demo_dataset()
        state_store.set_reconciliation(result, is_demo=True)
        audit_logger.log(
            action="Executed reconciliation on Synthetic Demo Dataset",
            tool_name="reconcile_gst_invoices",
            execution_status="Success",
            user=state_store.business_profile.get("owner_name", "Business Owner"),
            details=f"Processed {result['summary']['total_records']} invoices; ITC at risk: ₹{result['summary']['potential_itc_at_risk']:,.0f}.",
            category="reconciliation",
        )
        return jsonify({"ok": True, **result})

    @app.route("/api/reconciliation/upload", methods=["POST"])
    def upload_reconciliation_csvs():
        purchase_file = request.files.get("purchase_register")
        gstr2b_file = request.files.get("gstr2b")

        if not purchase_file or not gstr2b_file:
            audit_logger.log(
                action="CSV upload rejected — missing required file(s)",
                tool_name="reconcile_gst_invoices",
                execution_status="Error",
                details="Both purchase_register and gstr2b CSV files are required.",
                category="reconciliation",
            )
            return jsonify({
                "ok": False,
                "error": "Both Purchase Register CSV and GSTR-2B CSV files are required.",
                "expected_schema": EXPECTED_CSV_SCHEMA,
            }), 400

        if not purchase_file.filename.lower().endswith(".csv") or not gstr2b_file.filename.lower().endswith(".csv"):
            return jsonify({
                "ok": False,
                "error": "Only .csv files are accepted.",
            }), 400

        try:
            p_text = purchase_file.read().decode("utf-8-sig")
            g_text = gstr2b_file.read().decode("utf-8-sig")
            result = reconcile_csv_contents(p_text, g_text, is_demo=False)
            state_store.set_reconciliation(result, is_demo=False)
            audit_logger.log(
                action=f"Uploaded & reconciled CSVs ({purchase_file.filename}, {gstr2b_file.filename})",
                tool_name="reconcile_gst_invoices",
                execution_status="Success",
                user=state_store.business_profile.get("owner_name", "Business Owner"),
                details=f"Processed {result['summary']['total_records']} purchase rows; ITC exposure ₹{result['summary']['potential_itc_at_risk']:,.0f}.",
                category="reconciliation",
            )
            return jsonify({"ok": True, **result})
        except UnicodeDecodeError:
            return jsonify({
                "ok": False,
                "error": "CSV files must be UTF-8 encoded.",
            }), 400
        except CSVValidationError as exc:
            audit_logger.log(
                action="CSV validation failed",
                tool_name="reconcile_gst_invoices",
                execution_status="Error",
                details=str(exc),
                category="reconciliation",
            )
            return jsonify({
                "ok": False,
                "error": str(exc),
                "expected_schema": EXPECTED_CSV_SCHEMA,
            }), 400

    @app.route("/api/reconciliation/export", methods=["GET"])
    def export_reconciliation_csv():
        records = state_store.reconciliation.get("records", [])
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow([
            "Supplier",
            "Supplier GSTIN",
            "Invoice Number",
            "Invoice Date",
            "Books Taxable Value",
            "GSTR-2B Taxable Value",
            "Books GST",
            "GSTR-2B GST",
            "Match Status",
            "Potential ITC Exposure",
            "Recommended Action",
        ])
        for r in records:
            writer.writerow([
                r["supplier_name"],
                r["supplier_gstin"],
                r["invoice_number"],
                r["invoice_date"],
                r["books_taxable_value"],
                r["gstr2b_taxable_value"],
                r["books_gst"],
                r["gstr2b_gst"],
                r["match_status"],
                r["potential_itc_exposure"],
                r["recommended_action"],
            ])
        return Response(
            out.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=pennywise_reconciliation_report.csv"},
        )

    @app.route("/api/reconciliation/template/<kind>", methods=["GET"])
    def download_csv_template(kind: str):
        if kind == "purchase_register":
            path = DATA_DIR / "demo_purchase_register.csv"
            filename = "sample_purchase_register.csv"
        elif kind == "gstr2b":
            path = DATA_DIR / "demo_gstr2b.csv"
            filename = "sample_gstr2b.csv"
        else:
            return jsonify({"ok": False, "error": "Unknown template type."}), 404
        return Response(
            path.read_text(encoding="utf-8"),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.route("/api/suppliers", methods=["GET"])
    def get_suppliers():
        suppliers = state_store.reconciliation.get("suppliers", [])
        notices = state_store.list_notices()
        notice_by_gstin = {}
        for n in notices:
            notice_by_gstin.setdefault(n["supplier_gstin"], []).append(n)
        enriched = []
        for s in suppliers:
            item = dict(s)
            sup_notices = notice_by_gstin.get(s["supplier_gstin"], [])
            item["notice_count"] = len(sup_notices)
            if sup_notices:
                item["last_follow_up"] = f"{sup_notices[0]['approval_status']} ({sup_notices[0]['created_at']})"
            else:
                item["last_follow_up"] = s["follow_up_status"]
            enriched.append(item)
        return jsonify({
            "ok": True,
            "is_demo": state_store.reconciliation["summary"]["is_demo"],
            "suppliers": enriched,
        })

    @app.route("/api/suppliers/<gstin>", methods=["GET"])
    def get_supplier_detail(gstin: str):
        gstin_up = gstin.strip().upper()
        suppliers = state_store.reconciliation.get("suppliers", [])
        supplier = next((s for s in suppliers if s["supplier_gstin"] == gstin_up), None)
        if not supplier:
            return jsonify({"ok": False, "error": f"Supplier with GSTIN '{gstin_up}' not found."}), 404
        invoices = [
            r for r in state_store.reconciliation.get("records", [])
            if r["supplier_gstin"] == gstin_up
        ]
        notices = [n for n in state_store.list_notices() if n["supplier_gstin"] == gstin_up]
        return jsonify({
            "ok": True,
            "is_demo": state_store.reconciliation["summary"]["is_demo"],
            "supplier": supplier,
            "invoices": invoices,
            "notices": notices,
        })

    @app.route("/api/eway-bills", methods=["GET"])
    def get_eway_bills():
        return jsonify({"ok": True, **list_demo_eway_bills()})

    @app.route("/api/eway-bills/check", methods=["POST"])
    def run_eway_check():
        payload = request.get_json(silent=True) or {}
        ewb_no = (payload.get("ewb_number") or "").strip()
        inv_no = (payload.get("invoice_number") or "").strip()
        if not ewb_no and not inv_no:
            return jsonify({"ok": False, "error": "Provide an E-Way Bill number or Invoice number."}), 400

        goods_val = payload.get("goods_value")
        if goods_val in ("", None):
            parsed_val = None
        else:
            try:
                parsed_val = float(goods_val)
            except (TypeError, ValueError):
                return jsonify({"ok": False, "error": "Invalid goods_value number."}), 400

        result = check_eway_bill(
            ewb_number=ewb_no or None,
            invoice_number=inv_no or None,
            goods_value=parsed_val,
            invoice_date=payload.get("invoice_date") or None,
            valid_until=payload.get("valid_until") or None,
        )
        audit_logger.log(
            action=f"Checked E-Way Bill ({ewb_no or inv_no})",
            tool_name="check_eway_bill",
            execution_status="Success",
            user=state_store.business_profile.get("owner_name", "Business Owner"),
            details=f"Status: {result['validation_status']}. {result['remaining_validity']}",
            category="eway",
        )
        return jsonify({"ok": True, "record": result})

    @app.route("/api/copilot/chat", methods=["POST"])
    def copilot_chat():
        payload = request.get_json(silent=True) or {}
        message = (payload.get("message") or "").strip()
        mode = (payload.get("mode") or "live").strip().lower()
        thread_id = payload.get("thread_id") or None

        if not message:
            return jsonify({"ok": False, "error": "Message cannot be empty."}), 400

        if mode == "demo":
            result = orchestrate_service.run_demo_copilot_turn(
                message=message,
                reconciliation_data=state_store.reconciliation,
                thread_id=thread_id,
            )
            audit_logger.log(
                action=f"Copilot Demo Query: {message[:70]}",
                tool_name="demo_copilot_router",
                execution_status="Success",
                user=state_store.business_profile.get("owner_name", "Business Owner"),
                details="Responded in Demo Mode using deterministic Python tool data.",
                category="copilot",
            )
            return jsonify(result)

        # Live IBM watsonx Orchestrate mode — never fake responses!
        result = orchestrate_service.send_live_message(message=message, thread_id=thread_id)
        if result.get("ok"):
            audit_logger.log(
                action=f"IBM Orchestrate Query: {message[:70]}",
                tool_name="ibm_watsonx_orchestrate",
                execution_status="Success",
                user=state_store.business_profile.get("owner_name", "Business Owner"),
                details=f"Thread {result.get('thread_id')}",
                category="copilot",
            )
            return jsonify(result)

        audit_logger.log(
            action=f"IBM Orchestrate Query Failed: {message[:60]}",
            tool_name="ibm_watsonx_orchestrate",
            execution_status="Error",
            user=state_store.business_profile.get("owner_name", "Business Owner"),
            details=result.get("error", "Connection unavailable"),
            category="copilot",
        )
        return jsonify(result), 503

    @app.route("/api/notices", methods=["GET"])
    def list_notices():
        return jsonify({"ok": True, "notices": state_store.list_notices()})

    @app.route("/api/notices/generate", methods=["POST"])
    def generate_notice():
        payload = request.get_json(silent=True) or {}
        gstin = (payload.get("supplier_gstin") or "").strip().upper()
        inv_no = (payload.get("invoice_number") or "").strip()
        language = (payload.get("language") or "English").strip()

        suppliers = state_store.reconciliation.get("suppliers", [])
        records = state_store.reconciliation.get("records", [])

        supplier = next((s for s in suppliers if s["supplier_gstin"] == gstin), None)
        if not supplier:
            return jsonify({"ok": False, "error": "Selected supplier not found in current reconciliation."}), 404

        invoice = next(
            (r for r in records if r["supplier_gstin"] == gstin and r["invoice_number"] == inv_no),
            None,
        )
        if not invoice:
            return jsonify({"ok": False, "error": "Selected invoice not found for this supplier."}), 404

        generated = generate_supplier_notice(
            business=state_store.business_profile,
            supplier=supplier,
            invoice=invoice,
            language=language,
        )
        notice = state_store.create_notice_draft(
            supplier=supplier,
            invoice=invoice,
            language=generated["language"],
            subject=generated["subject"],
            body=generated["body"],
            generator_mode=generated["generator_mode"],
            notice_banner=generated["notice_banner"],
        )
        audit_logger.log(
            action=f"Generated {generated['language']} compliance notice for {supplier['supplier_name']} ({inv_no})",
            tool_name="granite_notice_generator",
            execution_status="Success",
            user=state_store.business_profile.get("owner_name", "Business Owner"),
            approval_status="Awaiting Review",
            details=f"Notice {notice['notice_id']} created in mode '{generated['generator_mode']}'.",
            category="notice",
        )
        return jsonify({"ok": True, "notice": notice})

    @app.route("/api/notices/<notice_id>/approve", methods=["POST"])
    def approve_notice(notice_id: str):
        payload = request.get_json(silent=True) or {}
        notice = state_store.get_notice(notice_id)
        if not notice:
            return jsonify({"ok": False, "error": "Notice not found."}), 404
        if notice["approval_status"] == "Rejected by Owner":
            return jsonify({"ok": False, "error": "Rejected notices cannot be approved. Generate a new draft."}), 400

        approved_by = (payload.get("approved_by") or "").strip()
        confirmed = bool(payload.get("approval_confirmed"))
        edited_body = payload.get("notice_body")
        edited_subject = payload.get("subject")
        recipient_email = payload.get("recipient_email")

        if not approved_by:
            return jsonify({"ok": False, "error": "Approver name is required."}), 400
        if not confirmed:
            return jsonify({"ok": False, "error": "Explicit approval confirmation checkbox must be checked."}), 400

        updates = {
            "owner_approved": True,
            "approval_confirmed": True,
            "approved_by": approved_by,
            "approved_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            "workflow_stage": "Approved by Business Owner",
            "approval_status": "Approved by Business Owner",
            "delivery_status": "Ready to Send (Owner Approved)",
        }
        if isinstance(edited_body, str) and edited_body.strip():
            updates["body"] = edited_body.strip()
        if isinstance(edited_subject, str) and edited_subject.strip():
            updates["subject"] = edited_subject.strip()
        if isinstance(recipient_email, str) and recipient_email.strip():
            updates["recipient_email"] = recipient_email.strip()

        updated = state_store.update_notice(notice_id, updates)
        audit_logger.log(
            action=f"Owner approved notice {notice_id} for {notice['supplier_name']}",
            tool_name="hitl_approval_gate",
            execution_status="Success",
            user=approved_by,
            approval_status="Approved by Business Owner",
            details=f"Invoice {notice['invoice_number']} approved for dispatch.",
            category="notice",
        )
        return jsonify({"ok": True, "notice": updated})

    @app.route("/api/notices/<notice_id>/reject", methods=["POST"])
    def reject_notice(notice_id: str):
        payload = request.get_json(silent=True) or {}
        notice = state_store.get_notice(notice_id)
        if not notice:
            return jsonify({"ok": False, "error": "Notice not found."}), 404

        reason = (payload.get("reason") or "Rejected by business owner during review").strip()
        updated = state_store.update_notice(
            notice_id,
            {
                "owner_approved": False,
                "approval_confirmed": False,
                "workflow_stage": "Rejected (Workflow Cancelled)",
                "approval_status": "Rejected by Owner",
                "rejection_reason": reason,
                "delivery_status": "Cancelled by Owner",
            },
        )
        audit_logger.log(
            action=f"Owner rejected notice {notice_id} — sending workflow cancelled",
            tool_name="hitl_approval_gate",
            execution_status="Cancelled",
            user=state_store.business_profile.get("owner_name", "Business Owner"),
            approval_status="Rejected by Owner",
            details=reason,
            category="notice",
        )
        return jsonify({"ok": True, "notice": updated})

    @app.route("/api/notices/<notice_id>/send", methods=["POST"])
    def send_notice_route(notice_id: str):
        payload = request.get_json(silent=True) or {}
        notice = state_store.get_notice(notice_id)
        if not notice:
            return jsonify({"ok": False, "error": "Notice not found."}), 404

        # Backend HITL Gate: verify both stored approval record AND explicit send confirmation
        final_confirm = bool(payload.get("final_confirmation"))
        recipient_email = (payload.get("recipient_email") or notice.get("recipient_email") or "").strip()
        subject = (payload.get("subject") or notice.get("subject") or "").strip()
        body = (payload.get("notice_body") or notice.get("body") or "").strip()

        try:
            if not final_confirm:
                raise ApprovalRequiredError(
                    "Final explicit send confirmation is required before invoking send_vendor_notice."
                )

            result = send_vendor_notice(
                supplier_name=notice["supplier_name"],
                recipient_email=recipient_email,
                invoice_number=notice["invoice_number"],
                subject=subject,
                notice_body=body,
                owner_approved=bool(notice.get("owner_approved")),
                approval_confirmed=bool(notice.get("approval_confirmed")),
                approved_by=notice.get("approved_by", ""),
                approval_status=notice.get("approval_status", ""),
                language=notice.get("language", "English"),
                notice_id=notice_id,
            )
        except ApprovalRequiredError as exc:
            audit_logger.log(
                action=f"Blocked unapproved send attempt for {notice_id}",
                tool_name="send_vendor_notice",
                execution_status="Blocked",
                user=state_store.business_profile.get("owner_name", "Business Owner"),
                approval_status=notice.get("approval_status", "Unapproved"),
                details=str(exc),
                category="notice",
            )
            return jsonify({"ok": False, "error": str(exc)}), 403
        except Exception as exc:
            audit_logger.log(
                action=f"Notice send failed for {notice_id}",
                tool_name="send_vendor_notice",
                execution_status="Error",
                user=notice.get("approved_by") or "Business Owner",
                approval_status=notice.get("approval_status", "Unknown"),
                details=str(exc),
                category="notice",
            )
            return jsonify({"ok": False, "error": str(exc)}), 400

        updated = state_store.update_notice(
            notice_id,
            {
                "recipient_email": recipient_email,
                "subject": subject,
                "body": body,
                "workflow_stage": result["workflow_stage"],
                "delivery_status": result["delivery_status"],
                "simulated": result["simulated"],
                "delivery_message": result["delivery_message"],
            },
        )
        audit_logger.log(
            action=f"Processed notice {notice_id} to {notice['supplier_name']}",
            tool_name="send_vendor_notice",
            execution_status="Simulated" if result["simulated"] else "Success",
            user=notice.get("approved_by", "Business Owner"),
            approval_status="Approved by Business Owner",
            details=result["delivery_message"],
            category="notice",
        )
        return jsonify({"ok": True, "notice": updated, "send_result": result})

    @app.route("/api/knowledge", methods=["GET"])
    def knowledge_hub():
        q = request.args.get("q", "")
        cat = request.args.get("category", "")
        return jsonify({"ok": True, **search_gst_knowledge_base(query=q, category=cat)})

    @app.route("/api/audit-logs", methods=["GET"])
    def get_audit_logs():
        category = request.args.get("category", "all")
        status = request.args.get("status", "all")
        return jsonify({
            "ok": True,
            "logs": audit_logger.list_entries(category=category, status=status, limit=200),
        })

    @app.route("/api/settings", methods=["GET", "POST"])
    def handle_settings():
        if request.method == "POST":
            payload = request.get_json(silent=True) or {}
            bp = payload.get("business_profile") or {}
            for key in ("name", "gstin", "state", "owner_name", "owner_email"):
                if isinstance(bp.get(key), str) and bp[key].strip():
                    state_store.business_profile[key] = bp[key].strip()
            prefs = payload.get("preferences") or {}
            for key in ("preferred_language", "notifications_enabled", "email_alerts", "eway_expiry_alerts", "theme"):
                if key in prefs:
                    state_store.user_preferences[key] = prefs[key]
            if "demo_mode" in payload and bool(payload["demo_mode"]) and not state_store.demo_mode:
                state_store.reset_to_demo()
            audit_logger.log(
                action="Updated workspace settings and preferences",
                tool_name="settings_manager",
                execution_status="Success",
                user=state_store.business_profile.get("owner_name", "Business Owner"),
                category="system",
            )
        return jsonify({
            "ok": True,
            "business_profile": state_store.business_profile,
            "preferences": state_store.user_preferences,
            "demo_mode": state_store.demo_mode,
            "integrations": settings.public_status(),
            "wxo_connection": orchestrate_service.get_connection_status(),
        })

    @app.route("/api/search", methods=["GET"])
    def global_search():
        q = (request.args.get("q") or "").strip().lower()
        if not q:
            return jsonify({"ok": True, "results": []})

        results = []
        for r in state_store.reconciliation.get("records", []):
            if q in r["invoice_number"].lower() or q in r["supplier_name"].lower() or q in r["supplier_gstin"].lower():
                results.append({
                    "type": "Invoice",
                    "title": f"{r['invoice_number']} — {r['supplier_name']}",
                    "subtitle": f"{r['match_status']} · ITC Risk ₹{r['potential_itc_exposure']:,.0f}",
                    "route": "reconciliation",
                })
        for s in state_store.reconciliation.get("suppliers", []):
            if q in s["supplier_name"].lower() or q in s["supplier_gstin"].lower():
                results.append({
                    "type": "Supplier",
                    "title": s["supplier_name"],
                    "subtitle": f"GSTIN {s['supplier_gstin']} · Exposure ₹{s['potential_itc_exposure']:,.0f}",
                    "route": "suppliers",
                })
        for e in list_demo_eway_bills().get("records", []):
            if q in e["ewb_number"].lower() or q in e["invoice_number"].lower() or q in e["supplier_name"].lower():
                results.append({
                    "type": "E-Way Bill",
                    "title": f"EWB {e['ewb_number']} ({e['invoice_number']})",
                    "subtitle": f"{e['validation_status']} · {e['supplier_name']}",
                    "route": "eway",
                })
        kb = search_gst_knowledge_base(query=q)
        for art in kb.get("articles", [])[:4]:
            results.append({
                "type": "Knowledge",
                "title": art["title"],
                "subtitle": art["category"],
                "route": "knowledge",
            })

        return jsonify({"ok": True, "results": results[:12]})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=settings.port, debug=settings.debug)
