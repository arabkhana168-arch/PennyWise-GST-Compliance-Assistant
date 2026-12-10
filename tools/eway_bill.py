"""Deterministic E-Way Bill verification tool (check_eway_bill)."""

import json
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

try:
    from ibm_watsonx_orchestrate.agent_builder.tools import tool
except Exception:  # pragma: no cover
    def tool(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator

from config import DATA_DIR

IST = timezone(timedelta(hours=5, minutes=30))

LEGAL_NOTICE = (
    "Requires Legal & Portal Verification: PennyWise checks provided/demo E-Way Bill records "
    "without live NIC portal integration. Do not infer statutory validity, extension eligibility, "
    "or state-specific exemptions from invoice value alone. Verify on ewaybillgst.gov.in."
)


def _load_demo_records() -> List[Dict[str, Any]]:
    path = DATA_DIR / "demo_eway_bills.json"
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return payload.get("records", [])


def list_demo_eway_bills(reference_time: Optional[datetime] = None) -> Dict[str, Any]:
    """Evaluate all bundled synthetic demo e-way bills using check_eway_bill."""
    records = _load_demo_records()
    evaluated = [
        check_eway_bill(ewb_number=rec["ewb_number"], reference_time_iso=reference_time.isoformat() if reference_time else None)
        for rec in records
    ]
    return {
        "is_demo": True,
        "disclaimer": "Synthetic demonstration E-Way Bill data. Not connected to the live NIC E-Way Bill portal.",
        "legal_notice": LEGAL_NOTICE,
        "records": evaluated,
    }


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return dt
    except ValueError:
        return None


def check_eway_bill(
    ewb_number: Optional[str] = None,
    invoice_number: Optional[str] = None,
    goods_value: Optional[float] = None,
    invoice_date: Optional[str] = None,
    valid_until: Optional[str] = None,
    distance_km: Optional[int] = None,
    reference_time_iso: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluate E-Way Bill validation status deterministically.

    Never assumes an E-Way Bill is valid based solely on invoice value,
    and never invents statutory extension rules.
    """
    now = _parse_iso(reference_time_iso) or datetime.now(IST)
    ewb_clean = (ewb_number or "").strip()
    inv_clean = (invoice_number or "").strip().lower()

    matched_record: Optional[Dict[str, Any]] = None
    is_demo_record = False
    for rec in _load_demo_records():
        if ewb_clean and rec.get("ewb_number") == ewb_clean:
            matched_record = dict(rec)
            is_demo_record = True
            break
        if inv_clean and rec.get("invoice_number", "").lower() == inv_clean:
            matched_record = dict(rec)
            is_demo_record = True
            break

    if matched_record is None:
        # Construct unverified inspection record from caller inputs without inventing expiry
        matched_record = {
            "ewb_number": ewb_clean or "Not Provided",
            "invoice_number": invoice_number or "Not Provided",
            "invoice_date": invoice_date or "Not Provided",
            "supplier_name": "Manual Lookup Entry",
            "supplier_gstin": "Not Available",
            "goods_value": goods_value,
            "taxable_value": None,
            "hsn_code": "Not Provided",
            "from_place": "Not Provided",
            "to_place": "Not Provided",
            "distance_km": distance_km,
            "generated_at": None,
            "valid_until": valid_until,
            "transport_mode": "Not Provided",
            "vehicle_number": None,
            "portal_status": "Unverified",
        }

    # Override fields only if caller explicitly supplied them on an ad-hoc check
    if goods_value is not None and not is_demo_record:
        matched_record["goods_value"] = goods_value
    if valid_until and not is_demo_record:
        matched_record["valid_until"] = valid_until

    warnings: List[str] = []
    timeline: List[Dict[str, str]] = []
    expiry_dt = _parse_iso(matched_record.get("valid_until"))
    gen_dt = _parse_iso(matched_record.get("generated_at"))

    if gen_dt:
        timeline.append({"stage": "E-Way Bill Generated", "timestamp": gen_dt.strftime("%d %b %Y, %I:%M %p IST"), "state": "completed"})
    else:
        timeline.append({"stage": "Generation Timestamp", "timestamp": "Not available in local record", "state": "warning"})

    if not matched_record.get("vehicle_number"):
        warnings.append("Part-B vehicle/transporter details missing or unverified.")
        timeline.append({"stage": "Part-B Vehicle Details", "timestamp": "Missing / Pending", "state": "warning"})
    else:
        timeline.append({"stage": f"Part-B Vehicle ({matched_record['vehicle_number']})", "timestamp": "Recorded", "state": "completed"})

    g_val = matched_record.get("goods_value")
    if g_val is not None:
        if float(g_val) > 50000:
            warnings.append(
                f"Consignment value ₹{float(g_val):,.0f} exceeds ₹50,000 general threshold; verify mandatory EWB generation & Part-B update (Rule 138 — verify state-specific rules)."
            )
        else:
            warnings.append(
                f"Consignment value is ₹{float(g_val):,.0f}. Do not assume exemption from invoice value alone—verify state intrastate thresholds and aggregate consignment rules."
            )

    portal_status = matched_record.get("portal_status", "Unverified")
    if portal_status == "Unverified" or expiry_dt is None:
        status = "Requires Verification"
        remaining_text = "Expiry timestamp unavailable; live NIC portal lookup required."
        warnings.append("Live NIC E-Way Bill portal verification is required because expiry or portal status is unconfirmed.")
        timeline.append({"stage": "Portal Validity Check", "timestamp": "Requires Verification", "state": "warning"})
    elif expiry_dt < now or portal_status == "Expired":
        status = "Expired"
        delta = now - expiry_dt
        hours = int(delta.total_seconds() // 3600)
        remaining_text = f"Expired {hours // 24}d {hours % 24}h ago (at {expiry_dt.strftime('%d %b %Y, %I:%M %p IST')})."
        warnings.append("E-Way Bill validity has expired. Do not move goods without verifying extension eligibility on the NIC portal.")
        timeline.append({"stage": "Validity Expiry", "timestamp": expiry_dt.strftime("%d %b %Y, %I:%M %p IST"), "state": "critical"})
    else:
        hours_left = (expiry_dt - now).total_seconds() / 3600.0
        if hours_left <= 24:
            status = "Expiring Soon"
            remaining_text = f"Expires in ~{max(1, int(round(hours_left)))} hours ({expiry_dt.strftime('%d %b %Y, %I:%M %p IST')})."
            warnings.append("E-Way Bill expires within 24 hours. Review transit status and check portal extension rules before expiry.")
            timeline.append({"stage": "Expiry Window", "timestamp": expiry_dt.strftime("%d %b %Y, %I:%M %p IST"), "state": "warning"})
        else:
            status = "Valid"
            days_left = int(hours_left // 24)
            rem_h = int(hours_left % 24)
            remaining_text = f"Valid for {days_left}d {rem_h}h (until {expiry_dt.strftime('%d %b %Y, %I:%M %p IST')})."
            timeline.append({"stage": "Valid Until", "timestamp": expiry_dt.strftime("%d %b %Y, %I:%M %p IST"), "state": "completed"})

    matched_record.update(
        {
            "is_demo": is_demo_record,
            "validation_status": status,
            "remaining_validity": remaining_text,
            "warnings": warnings,
            "timeline": timeline,
            "legal_notice": LEGAL_NOTICE,
            "checked_at": now.isoformat(),
        }
    )
    return matched_record


@tool(
    name="check_eway_bill",
    description="Check an E-Way Bill record by EWB number or invoice number and evaluate validity status, expiry warnings, and verification requirements.",
)
def wxo_check_eway_bill(
    ewb_number: Optional[str] = None,
    invoice_number: Optional[str] = None,
    goods_value: Optional[float] = None,
    invoice_date: Optional[str] = None,
    valid_until: Optional[str] = None,
    distance_km: Optional[int] = None,
) -> Dict[str, Any]:
    """IBM watsonx Orchestrate @tool wrapper for check_eway_bill."""
    return check_eway_bill(
        ewb_number=ewb_number,
        invoice_number=invoice_number,
        goods_value=goods_value,
        invoice_date=invoice_date,
        valid_until=valid_until,
        distance_km=distance_km,
    )
