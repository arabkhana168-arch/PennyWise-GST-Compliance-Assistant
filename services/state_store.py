"""Central application state store for PennyWise (reconciliation, notices, settings, threads)."""

import threading
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from config import settings
from tools.reconciliation import reconcile_demo_dataset

IST = timezone(timedelta(hours=5, minutes=30))


class StateStore:
    """Thread-safe in-memory state store seeded with deterministic demo data."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.demo_mode: bool = True
        self.business_profile: Dict[str, Any] = dict(settings.DEMO_BUSINESS)
        self.user_preferences: Dict[str, Any] = {
            "preferred_language": "English",
            "notifications_enabled": True,
            "email_alerts": True,
            "eway_expiry_alerts": True,
            "theme": "light",
        }
        self.reconciliation: Dict[str, Any] = reconcile_demo_dataset()
        self.notices: List[Dict[str, Any]] = []
        self.chat_threads: List[Dict[str, Any]] = []

    def reset_to_demo(self) -> Dict[str, Any]:
        with self._lock:
            self.demo_mode = True
            self.business_profile = dict(settings.DEMO_BUSINESS)
            self.reconciliation = reconcile_demo_dataset()
            return self.reconciliation

    def set_reconciliation(self, data: Dict[str, Any], is_demo: bool) -> None:
        with self._lock:
            self.demo_mode = is_demo
            self.reconciliation = data

    def create_notice_draft(
        self,
        supplier: Dict[str, Any],
        invoice: Dict[str, Any],
        language: str,
        subject: str,
        body: str,
        generator_mode: str,
        notice_banner: str,
    ) -> Dict[str, Any]:
        now = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
        notice = {
            "notice_id": f"NTC-{uuid.uuid4().hex[:8].upper()}",
            "created_at": now,
            "updated_at": now,
            "supplier_name": supplier["supplier_name"],
            "supplier_gstin": supplier["supplier_gstin"],
            "recipient_email": supplier.get("supplier_email") or "",
            "invoice_number": invoice["invoice_number"],
            "invoice_date": invoice.get("invoice_date", ""),
            "books_gst": invoice.get("books_gst", 0.0),
            "gstr2b_gst": invoice.get("gstr2b_gst", 0.0),
            "potential_itc_exposure": invoice.get("potential_itc_exposure", 0.0),
            "match_status": invoice.get("match_status", ""),
            "language": language,
            "subject": subject,
            "body": body,
            "generator_mode": generator_mode,
            "notice_banner": notice_banner,
            "workflow_stage": "Awaiting Review",
            "approval_status": "Awaiting Review",
            "owner_approved": False,
            "approval_confirmed": False,
            "approved_by": "",
            "approved_at": None,
            "rejection_reason": None,
            "delivery_status": "Pending Owner Approval",
            "simulated": None,
            "delivery_message": "",
        }
        with self._lock:
            self.notices.insert(0, notice)
        return notice

    def get_notice(self, notice_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            for item in self.notices:
                if item["notice_id"] == notice_id:
                    return dict(item)
        return None

    def update_notice(self, notice_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            for item in self.notices:
                if item["notice_id"] == notice_id:
                    item.update(updates)
                    item["updated_at"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
                    return dict(item)
        return None

    def list_notices(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(n) for n in self.notices]


state_store = StateStore()
