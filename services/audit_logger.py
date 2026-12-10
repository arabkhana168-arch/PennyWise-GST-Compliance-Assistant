"""Thread-safe Audit & Activity Logger with credential redaction."""

import re
import threading
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

IST = timezone(timedelta(hours=5, minutes=30))

_SENSITIVE_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(api[_-]?key|token|password|secret)\s*[:=]\s*\S+", re.IGNORECASE),
]


def _redact(text: Optional[str]) -> str:
    val = str(text or "")
    for pat in _SENSITIVE_PATTERNS:
        val = pat.sub(r"\1[REDACTED]", val)
    return val


class AuditLogger:
    """In-memory structured activity and compliance audit trail."""

    def __init__(self, max_entries: int = 500) -> None:
        self._lock = threading.Lock()
        self._entries: List[Dict[str, Any]] = []
        self._max_entries = max_entries

    def log(
        self,
        action: str,
        tool_name: str,
        execution_status: str,
        user: str = "Business Owner",
        approval_status: str = "N/A",
        details: str = "",
        category: str = "system",
    ) -> Dict[str, Any]:
        entry = {
            "id": f"LOG-{uuid.uuid4().hex[:8].upper()}",
            "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            "timestamp_iso": datetime.now(IST).isoformat(),
            "action": _redact(action),
            "user": _redact(user),
            "tool_name": _redact(tool_name),
            "execution_status": _redact(execution_status),
            "approval_status": _redact(approval_status),
            "details": _redact(details),
            "category": category,
        }
        with self._lock:
            self._entries.insert(0, entry)
            if len(self._entries) > self._max_entries:
                self._entries = self._entries[: self._max_entries]
        return entry

    def list_entries(
        self,
        category: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._entries)
        if category and category != "all":
            items = [e for e in items if e.get("category") == category]
        if status and status != "all":
            items = [
                e
                for e in items
                if e.get("execution_status", "").lower() == status.lower()
            ]
        return items[:limit]


audit_logger = AuditLogger()
