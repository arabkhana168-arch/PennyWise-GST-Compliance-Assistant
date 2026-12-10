"""Vendor Notice Tool (send_vendor_notice) with strict backend HITL approval enforcement."""

import smtplib
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from typing import Any, Dict, Optional

try:
    from ibm_watsonx_orchestrate.agent_builder.tools import tool
except Exception:  # pragma: no cover
    def tool(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator

from config import settings

IST = timezone(timedelta(hours=5, minutes=30))


class ApprovalRequiredError(PermissionError):
    """Raised when a vendor notice send is attempted without verified backend owner approval."""


def _dispatch_smtp_email(
    recipient_email: str,
    subject: str,
    body: str,
) -> Dict[str, Any]:
    """Send an actual email only when SMTP environment variables are configured."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = recipient_email
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        server.starttls()
        server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(msg)

    return {
        "delivered": True,
        "simulated": False,
        "delivery_channel": "smtp",
        "delivery_message": f"Email transmitted via SMTP to {recipient_email}.",
    }


def send_vendor_notice(
    supplier_name: str,
    recipient_email: str,
    invoice_number: str,
    subject: str,
    notice_body: str,
    owner_approved: bool = False,
    approval_confirmed: bool = False,
    approved_by: str = "",
    approval_status: str = "",
    language: str = "English",
    notice_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Dispatch (or simulate dispatch of) a supplier GST compliance notice.

    CRITICAL HITL SECURITY RULE:
    Never sends any notice unless owner_approved is True, approval_confirmed is True,
    approved_by is non-empty, and approval_status == 'Approved by Business Owner'.
    """
    if not owner_approved or not approval_confirmed:
        raise ApprovalRequiredError(
            "Human-in-the-Loop Gate Blocked: Explicit business owner approval and confirmation checkbox are required before sending."
        )
    if approval_status != "Approved by Business Owner":
        raise ApprovalRequiredError(
            f"Human-in-the-Loop Gate Blocked: Notice status must be 'Approved by Business Owner' (got '{approval_status or 'None'}')."
        )
    if not (approved_by or "").strip():
        raise ApprovalRequiredError(
            "Human-in-the-Loop Gate Blocked: Approver name/identity ('approved_by') is required."
        )
    if not (recipient_email or "").strip() or "@" not in recipient_email:
        raise ValueError("A valid recipient email address is required to process sending.")
    if not (notice_body or "").strip():
        raise ValueError("Notice body cannot be empty.")

    now_str = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")

    if settings.has_smtp_credentials:
        delivery = _dispatch_smtp_email(recipient_email.strip(), subject.strip(), notice_body)
        final_stage = "Delivered (SMTP)"
    else:
        delivery = {
            "delivered": False,
            "simulated": True,
            "delivery_channel": "simulated_demo",
            "delivery_message": "SIMULATED DEMO – No real notice was sent. Configure SMTP credentials in .env for live email delivery.",
        }
        final_stage = "Simulated Demo (No Real Notice Sent)"

    return {
        "notice_id": notice_id or f"NTC-{datetime.now(IST).strftime('%Y%m%d%H%M%S')}",
        "supplier_name": supplier_name,
        "recipient_email": recipient_email.strip(),
        "invoice_number": invoice_number,
        "language": language,
        "approved_by": approved_by.strip(),
        "approval_status": approval_status,
        "workflow_stage": "Delivery Status",
        "delivery_status": final_stage,
        "processed_at": now_str,
        **delivery,
    }


@tool(
    name="send_vendor_notice",
    description="Send a GST compliance notice to a supplier ONLY after explicit Business Owner approval has been verified on the backend.",
)
def wxo_send_vendor_notice(
    supplier_name: str,
    recipient_email: str,
    invoice_number: str,
    subject: str,
    notice_body: str,
    owner_approved: bool = False,
    approval_confirmed: bool = False,
    approved_by: str = "",
    approval_status: str = "",
    language: str = "English",
) -> Dict[str, Any]:
    """IBM watsonx Orchestrate @tool wrapper for send_vendor_notice."""
    return send_vendor_notice(
        supplier_name=supplier_name,
        recipient_email=recipient_email,
        invoice_number=invoice_number,
        subject=subject,
        notice_body=notice_body,
        owner_approved=owner_approved,
        approval_confirmed=approval_confirmed,
        approved_by=approved_by,
        approval_status=approval_status,
        language=language,
    )
