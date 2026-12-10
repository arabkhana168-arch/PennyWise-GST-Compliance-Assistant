"""Comprehensive test suite for PennyWise tools, Flask API, and HITL security."""

import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app
from services.state_store import state_store
from tools.eway_bill import check_eway_bill
from tools.reconciliation import reconcile_demo_dataset
from tools.vendor_notice import ApprovalRequiredError, send_vendor_notice


class PennyWiseTestCase(unittest.TestCase):
    def setUp(self):
        state_store.reset_to_demo()
        state_store.notices.clear()
        flask_app = create_app()
        flask_app.config["TESTING"] = True
        self.client = flask_app.test_client()

    def test_demo_reconciliation_exact_numbers(self):
        result = reconcile_demo_dataset()
        summary = result["summary"]
        self.assertTrue(summary["is_demo"])
        self.assertEqual(summary["total_records"], 10)
        self.assertEqual(summary["exact_matches"], 5)
        self.assertEqual(summary["fuzzy_matches"], 1)
        self.assertEqual(summary["duplicate_invoices"], 1)
        self.assertEqual(summary["value_mismatches"], 1)
        self.assertEqual(summary["missing_invoices"], 2)
        self.assertEqual(summary["potential_itc_at_risk"], 23400.0)

    def test_dashboard_and_suppliers_api(self):
        resp = self.client.get("/api/dashboard")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["summary"]["potential_itc_at_risk"], 23400.0)
        self.assertGreaterEqual(len(data["recommendations"]), 4)

        sup_resp = self.client.get("/api/suppliers")
        self.assertEqual(sup_resp.status_code, 200)
        suppliers = sup_resp.get_json()["suppliers"]
        self.assertEqual(suppliers[0]["supplier_name"], "Surya Electricals & Controls")
        self.assertEqual(suppliers[0]["potential_itc_exposure"], 9000.0)

        detail_resp = self.client.get("/api/suppliers/19AADCS4821K1Z2")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(len(detail_resp.get_json()["invoices"]), 1)

    def test_csv_upload_validation_and_reconciliation(self):
        bad_csv = b"wrong_col,other\n1,2\n"
        resp = self.client.post(
            "/api/reconciliation/upload",
            data={
                "purchase_register": (io.BytesIO(bad_csv), "pr.csv"),
                "gstr2b": (io.BytesIO(bad_csv), "g2b.csv"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("missing required columns", resp.get_json()["error"].lower())

        good_pr = (
            "invoice_number,invoice_date,supplier_name,supplier_gstin,taxable_value,gst_amount\n"
            "INV-1,2026-11-01,Alpha Traders,19AAAAA0000A1Z5,10000,1800\n"
            "INV-2,2026-11-02,Beta Traders,19BBBBB0000B1Z5,20000,3600\n"
        ).encode("utf-8")
        good_g2b = (
            "invoice_number,invoice_date,supplier_name,supplier_gstin,taxable_value,gst_amount\n"
            "INV-1,2026-11-01,Alpha Traders,19AAAAA0000A1Z5,10000,1800\n"
        ).encode("utf-8")
        ok_resp = self.client.post(
            "/api/reconciliation/upload",
            data={
                "purchase_register": (io.BytesIO(good_pr), "pr.csv"),
                "gstr2b": (io.BytesIO(good_g2b), "g2b.csv"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(ok_resp.status_code, 200)
        summary = ok_resp.get_json()["summary"]
        self.assertFalse(summary["is_demo"])
        self.assertEqual(summary["exact_matches"], 1)
        self.assertEqual(summary["missing_invoices"], 1)
        self.assertEqual(summary["potential_itc_at_risk"], 3600.0)

    def test_eway_bill_tool_and_no_value_assumption(self):
        expired = check_eway_bill(ewb_number="141098273645", reference_time_iso="2026-12-07T12:00:00+05:30")
        self.assertEqual(expired["validation_status"], "Expired")

        exp_soon = check_eway_bill(ewb_number="141098280319", reference_time_iso="2026-12-07T20:00:00+05:30")
        self.assertEqual(exp_soon["validation_status"], "Expiring Soon")

        adhoc_low_val = check_eway_bill(ewb_number="999999999999", goods_value=12000)
        self.assertEqual(adhoc_low_val["validation_status"], "Requires Verification")

    def test_hitl_notice_approval_gate_enforced_on_backend(self):
        with self.assertRaises(ApprovalRequiredError):
            send_vendor_notice(
                supplier_name="Surya Electricals",
                recipient_email="test@example.com",
                invoice_number="SEC/26-27/104",
                subject="Test",
                notice_body="Test body",
                owner_approved=False,
                approval_confirmed=False,
            )

        gen_resp = self.client.post(
            "/api/notices/generate",
            json={
                "supplier_gstin": "19AADCS4821K1Z2",
                "invoice_number": "SEC/26-27/104",
                "language": "Bengali",
            },
        )
        self.assertEqual(gen_resp.status_code, 200)
        notice = gen_resp.get_json()["notice"]
        nid = notice["notice_id"]
        self.assertEqual(notice["language"], "Bengali")
        self.assertEqual(notice["approval_status"], "Awaiting Review")

        # Attempt send BEFORE owner approval -> blocked 403
        blocked_resp = self.client.post(
            f"/api/notices/{nid}/send",
            json={"final_confirmation": True},
        )
        self.assertEqual(blocked_resp.status_code, 403)

        # Approve notice
        app_resp = self.client.post(
            f"/api/notices/{nid}/approve",
            json={"approved_by": "Anirban Chatterjee", "approval_confirmed": True},
        )
        self.assertEqual(app_resp.status_code, 200)
        self.assertEqual(app_resp.get_json()["notice"]["approval_status"], "Approved by Business Owner")

        # Send after approval -> succeeds in SIMULATED DEMO mode
        send_resp = self.client.post(
            f"/api/notices/{nid}/send",
            json={"final_confirmation": True},
        )
        self.assertEqual(send_resp.status_code, 200)
        send_data = send_resp.get_json()
        self.assertTrue(send_data["send_result"]["simulated"])
        self.assertIn("SIMULATED DEMO", send_data["send_result"]["delivery_message"])

        # Reject workflow test
        gen_hindi = self.client.post(
            "/api/notices/generate",
            json={
                "supplier_gstin": "19AABCE7712M1Z8",
                "invoice_number": "EFL-889",
                "language": "Hindi",
            },
        ).get_json()["notice"]
        rej_resp = self.client.post(f"/api/notices/{gen_hindi['notice_id']}/reject", json={"reason": "Amount clarified"})
        self.assertEqual(rej_resp.status_code, 200)
        self.assertEqual(rej_resp.get_json()["notice"]["approval_status"], "Rejected by Owner")
        send_rej = self.client.post(f"/api/notices/{gen_hindi['notice_id']}/send", json={"final_confirmation": True})
        self.assertEqual(send_rej.status_code, 403)

    def test_copilot_honest_live_error_and_demo_mode(self):
        from config import settings
        orig_key, orig_tok = settings.wxo_api_key, settings.wxo_bearer_token
        try:
            settings.wxo_api_key = ""
            settings.wxo_bearer_token = ""
            live_resp = self.client.post("/api/copilot/chat", json={"message": "Show ITC at risk", "mode": "live"})
            self.assertEqual(live_resp.status_code, 503)
            self.assertFalse(live_resp.get_json()["ok"])
        finally:
            settings.wxo_api_key = orig_key
            settings.wxo_bearer_token = orig_tok

        demo_resp = self.client.post("/api/copilot/chat", json={"message": "Show ITC at risk", "mode": "demo"})
        self.assertEqual(demo_resp.status_code, 200)
        demo_data = demo_resp.get_json()
        self.assertEqual(demo_data["mode"], "demo")
        self.assertIn("23,400", demo_data["reply"])

    def test_knowledge_search_logs_and_homepage(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"PennyWise", home.data)

        kb = self.client.get("/api/knowledge?q=GSTR-2B").get_json()
        self.assertGreaterEqual(kb["total_results"], 1)

        search = self.client.get("/api/search?q=Surya").get_json()
        self.assertGreaterEqual(len(search["results"]), 1)

        logs = self.client.get("/api/audit-logs").get_json()
        self.assertGreaterEqual(len(logs["logs"]), 1)


if __name__ == "__main__":
    unittest.main()
