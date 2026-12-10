"""Deterministic Purchase Register vs GSTR-2B Reconciliation Engine."""

import csv
import io
import re
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple

try:
    from ibm_watsonx_orchestrate.agent_builder.tools import tool
except Exception:  # pragma: no cover - fallback if ADK is unavailable
    def tool(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator

from config import DATA_DIR

EXPECTED_CSV_SCHEMA = {
    "purchase_register": {
        "required": [
            "invoice_number",
            "invoice_date",
            "supplier_name",
            "supplier_gstin",
            "taxable_value",
        ],
        "tax_required_one_of": ["gst_amount", "cgst+sgst+igst"],
        "optional": ["supplier_email", "cgst", "sgst", "igst"],
    },
    "gstr2b": {
        "required": [
            "invoice_number",
            "invoice_date",
            "supplier_gstin",
            "taxable_value",
        ],
        "tax_required_one_of": ["gst_amount", "cgst+sgst+igst"],
        "optional": ["supplier_name", "filing_status", "cgst", "sgst", "igst"],
    },
}

TOLERANCE_INR = 1.0


class CSVValidationError(ValueError):
    """Raised when uploaded CSV data fails schema or value validation."""


def _normalize_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (header or "").strip().lower()).strip("_")


def _normalize_invoice_number(inv: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (inv or "").strip().upper())


def _ocr_canonical(inv: str) -> str:
    """Normalize common OCR/typo confusions (O->0, I/L->1, S->5) for fuzzy matching."""
    cleaned = _normalize_invoice_number(inv)
    return cleaned.translate(str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5"}))


def _parse_amount(raw: Any, field_name: str, row_num: int) -> float:
    text = str(raw or "").strip().replace(",", "").replace("₹", "")
    if text == "":
        return 0.0
    try:
        return round(float(text), 2)
    except ValueError as exc:
        raise CSVValidationError(
            f"Row {row_num}: Invalid numeric value '{raw}' in column '{field_name}'."
        ) from exc


def parse_gst_csv(csv_text: str, dataset_type: str) -> List[Dict[str, Any]]:
    """Parse and strictly validate a Purchase Register or GSTR-2B CSV string."""
    if not csv_text or not csv_text.strip():
        raise CSVValidationError(f"{dataset_type} CSV file is empty.")

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames:
        raise CSVValidationError(f"{dataset_type} CSV has no header row.")

    header_map = {_normalize_header(h): h for h in reader.fieldnames if h is not None}
    schema = EXPECTED_CSV_SCHEMA[dataset_type]

    missing_cols = [col for col in schema["required"] if col not in header_map]
    has_gst_col = "gst_amount" in header_map or all(
        c in header_map for c in ("cgst", "sgst", "igst")
    )
    if not has_gst_col:
        missing_cols.append("gst_amount (or cgst, sgst, igst)")

    if missing_cols:
        raise CSVValidationError(
            f"{dataset_type} CSV is missing required columns: {', '.join(missing_cols)}. "
            f"Expected columns: {', '.join(schema['required'])}, gst_amount."
        )

    rows: List[Dict[str, Any]] = []
    for idx, raw_row in enumerate(reader, start=2):
        # Skip completely blank lines
        if not any((v or "").strip() for v in raw_row.values()):
            continue

        def get_val(col: str) -> str:
            orig = header_map.get(col)
            return (raw_row.get(orig) or "").strip() if orig else ""

        inv_no = get_val("invoice_number")
        gstin = get_val("supplier_gstin").upper()
        if not inv_no:
            raise CSVValidationError(f"{dataset_type} row {idx}: 'invoice_number' cannot be blank.")
        if not gstin:
            raise CSVValidationError(f"{dataset_type} row {idx}: 'supplier_gstin' cannot be blank.")

        taxable = _parse_amount(get_val("taxable_value"), "taxable_value", idx)
        cgst = _parse_amount(get_val("cgst"), "cgst", idx) if "cgst" in header_map else 0.0
        sgst = _parse_amount(get_val("sgst"), "sgst", idx) if "sgst" in header_map else 0.0
        igst = _parse_amount(get_val("igst"), "igst", idx) if "igst" in header_map else 0.0

        if "gst_amount" in header_map and get_val("gst_amount") != "":
            gst_amt = _parse_amount(get_val("gst_amount"), "gst_amount", idx)
        else:
            gst_amt = round(cgst + sgst + igst, 2)

        rows.append(
            {
                "row_number": idx,
                "invoice_number": inv_no,
                "normalized_invoice": _normalize_invoice_number(inv_no),
                "invoice_date": get_val("invoice_date"),
                "supplier_name": get_val("supplier_name") or f"Supplier ({gstin})",
                "supplier_gstin": gstin,
                "taxable_value": taxable,
                "cgst": cgst,
                "sgst": sgst,
                "igst": igst,
                "gst_amount": gst_amt,
                "supplier_email": get_val("supplier_email"),
                "filing_status": get_val("filing_status"),
            }
        )

    if not rows:
        raise CSVValidationError(f"{dataset_type} CSV contains headers but zero invoice rows.")

    return rows


def _build_supplier_summaries(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Aggregate deterministic supplier risk metrics from reconciled invoice records."""
    by_supplier: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        gstin = rec["supplier_gstin"]
        entry = by_supplier.setdefault(
            gstin,
            {
                "supplier_name": rec["supplier_name"],
                "supplier_gstin": gstin,
                "supplier_email": rec.get("supplier_email") or "",
                "total_purchase_value": 0.0,
                "total_books_gst": 0.0,
                "potential_itc_exposure": 0.0,
                "invoice_count": 0,
                "exact_matches": 0,
                "fuzzy_matches": 0,
                "mismatches": 0,
                "missing_count": 0,
                "duplicate_count": 0,
                "issues": [],
                "follow_up_status": "No Action Needed",
            },
        )
        entry["invoice_count"] += 1
        entry["total_purchase_value"] = round(
            entry["total_purchase_value"] + rec["books_taxable_value"], 2
        )
        entry["total_books_gst"] = round(entry["total_books_gst"] + rec["books_gst"], 2)
        entry["potential_itc_exposure"] = round(
            entry["potential_itc_exposure"] + rec["potential_itc_exposure"], 2
        )
        if not entry["supplier_email"] and rec.get("supplier_email"):
            entry["supplier_email"] = rec["supplier_email"]

        status = rec["match_status"]
        if status == "Matched":
            entry["exact_matches"] += 1
        elif status == "Fuzzy Matched":
            entry["fuzzy_matches"] += 1
            entry["issues"].append(rec)
        elif status == "Value Mismatch":
            entry["mismatches"] += 1
            entry["issues"].append(rec)
        elif status == "Missing":
            entry["missing_count"] += 1
            entry["issues"].append(rec)
        elif status == "Duplicate":
            entry["duplicate_count"] += 1
            entry["issues"].append(rec)

    suppliers = list(by_supplier.values())
    for s in suppliers:
        issue_count = s["mismatches"] + s["missing_count"] + s["duplicate_count"] + s["fuzzy_matches"]
        if s["potential_itc_exposure"] >= 6000 or s["missing_count"] > 0:
            s["risk_level"] = "High"
            s["follow_up_status"] = "Pending Supplier Notice"
            s["recommended_action"] = "Issue GST discrepancy notice and request GSTR-1 amendment before GSTR-3B filing."
        elif s["potential_itc_exposure"] > 0 or issue_count > 0:
            s["risk_level"] = "Medium"
            if s["duplicate_count"] > 0:
                s["follow_up_status"] = "Internal Books Review"
                s["recommended_action"] = "Remove duplicate purchase register entry prior to claiming ITC."
            elif s["fuzzy_matches"] > 0:
                s["follow_up_status"] = "Verification Pending"
                s["recommended_action"] = "Confirm invoice number typo between Purchase Register and GSTR-2B."
            else:
                s["follow_up_status"] = "Pending Verification"
                s["recommended_action"] = "Reconcile taxable value and GST difference with supplier."
        else:
            s["risk_level"] = "Low"
            s["follow_up_status"] = "Compliant"
            s["recommended_action"] = "All invoices reconciled with GSTR-2B."

    suppliers.sort(key=lambda item: (-item["potential_itc_exposure"], -item["missing_count"], item["supplier_name"]))
    return suppliers


def reconcile_csv_contents(
    purchase_csv_text: str,
    gstr2b_csv_text: str,
    is_demo: bool = False,
) -> Dict[str, Any]:
    """Deterministically reconcile Purchase Register CSV against GSTR-2B CSV."""
    purchase_rows = parse_gst_csv(purchase_csv_text, "purchase_register")
    gstr2b_rows = parse_gst_csv(gstr2b_csv_text, "gstr2b")

    # Index GSTR-2B rows by (gstin, normalized_invoice) and by gstin
    g2b_by_key: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    g2b_by_gstin: Dict[str, List[int]] = defaultdict(list)
    for idx, g_row in enumerate(gstr2b_rows):
        g2b_by_key[(g_row["supplier_gstin"], g_row["normalized_invoice"])].append(idx)
        g2b_by_gstin[g_row["supplier_gstin"]].append(idx)

    used_g2b_indices = set()
    seen_purchase_keys = set()
    records: List[Dict[str, Any]] = []

    exact_count = 0
    fuzzy_count = 0
    missing_count = 0
    duplicate_count = 0
    mismatch_count = 0
    total_itc_exposure = 0.0
    total_tax_difference = 0.0
    total_books_gst = 0.0
    total_g2b_gst = 0.0

    # Pass 1: Duplicate detection & Exact / Value Mismatch matching
    pending_for_fuzzy: List[Tuple[int, Dict[str, Any]]] = []
    preliminary_results: Dict[int, Dict[str, Any]] = {}

    for p_idx, p_row in enumerate(purchase_rows):
        total_books_gst += p_row["gst_amount"]
        key = (p_row["supplier_gstin"], p_row["normalized_invoice"])

        if key in seen_purchase_keys:
            duplicate_count += 1
            exposure = round(p_row["gst_amount"], 2)
            total_itc_exposure += exposure
            total_tax_difference += exposure
            preliminary_results[p_idx] = {
                "record_id": f"REC-{p_idx + 1:03d}",
                "supplier_name": p_row["supplier_name"],
                "supplier_gstin": p_row["supplier_gstin"],
                "supplier_email": p_row["supplier_email"],
                "invoice_number": p_row["invoice_number"],
                "invoice_date": p_row["invoice_date"],
                "gstr2b_invoice_number": p_row["invoice_number"],
                "gstr2b_invoice_date": "-",
                "books_taxable_value": p_row["taxable_value"],
                "gstr2b_taxable_value": 0.0,
                "books_gst": p_row["gst_amount"],
                "gstr2b_gst": 0.0,
                "tax_difference": exposure,
                "match_status": "Duplicate",
                "similarity_score": 1.0,
                "potential_itc_exposure": exposure,
                "recommended_action": "Duplicate entry in Purchase Register. Reverse duplicate ITC claim immediately.",
                "details": f"Invoice {p_row['invoice_number']} from {p_row['supplier_name']} appears more than once in Purchase Register.",
            }
            continue

        seen_purchase_keys.add(key)

        candidate_indices = [i for i in g2b_by_key.get(key, []) if i not in used_g2b_indices]
        if candidate_indices:
            g_idx = candidate_indices[0]
            used_g2b_indices.add(g_idx)
            g_row = gstr2b_rows[g_idx]
            total_g2b_gst += g_row["gst_amount"]

            val_diff = abs(p_row["taxable_value"] - g_row["taxable_value"])
            gst_diff = round(p_row["gst_amount"] - g_row["gst_amount"], 2)

            if val_diff <= TOLERANCE_INR and abs(gst_diff) <= TOLERANCE_INR:
                exact_count += 1
                preliminary_results[p_idx] = {
                    "record_id": f"REC-{p_idx + 1:03d}",
                    "supplier_name": p_row["supplier_name"],
                    "supplier_gstin": p_row["supplier_gstin"],
                    "supplier_email": p_row["supplier_email"],
                    "invoice_number": p_row["invoice_number"],
                    "invoice_date": p_row["invoice_date"],
                    "gstr2b_invoice_number": g_row["invoice_number"],
                    "gstr2b_invoice_date": g_row["invoice_date"],
                    "books_taxable_value": p_row["taxable_value"],
                    "gstr2b_taxable_value": g_row["taxable_value"],
                    "books_gst": p_row["gst_amount"],
                    "gstr2b_gst": g_row["gst_amount"],
                    "tax_difference": 0.0,
                    "match_status": "Matched",
                    "similarity_score": 1.0,
                    "potential_itc_exposure": 0.0,
                    "recommended_action": "Eligible for ITC claim in GSTR-3B.",
                    "details": "Exact match on GSTIN, invoice number, taxable value, and GST amount.",
                }
            else:
                mismatch_count += 1
                exposure = round(max(0.0, gst_diff), 2)
                abs_diff = round(abs(gst_diff), 2)
                total_itc_exposure += exposure
                total_tax_difference += abs_diff
                preliminary_results[p_idx] = {
                    "record_id": f"REC-{p_idx + 1:03d}",
                    "supplier_name": p_row["supplier_name"],
                    "supplier_gstin": p_row["supplier_gstin"],
                    "supplier_email": p_row["supplier_email"],
                    "invoice_number": p_row["invoice_number"],
                    "invoice_date": p_row["invoice_date"],
                    "gstr2b_invoice_number": g_row["invoice_number"],
                    "gstr2b_invoice_date": g_row["invoice_date"],
                    "books_taxable_value": p_row["taxable_value"],
                    "gstr2b_taxable_value": g_row["taxable_value"],
                    "books_gst": p_row["gst_amount"],
                    "gstr2b_gst": g_row["gst_amount"],
                    "tax_difference": abs_diff,
                    "match_status": "Value Mismatch",
                    "similarity_score": 1.0,
                    "potential_itc_exposure": exposure,
                    "recommended_action": f"Restrict ITC to GSTR-2B amount (₹{g_row['gst_amount']:,.0f}) and request supplier credit/debit note or GSTR-1 amendment.",
                    "details": (
                        f"Books record ₹{p_row['taxable_value']:,.0f} taxable / ₹{p_row['gst_amount']:,.0f} GST, "
                        f"but GSTR-2B shows ₹{g_row['taxable_value']:,.0f} taxable / ₹{g_row['gst_amount']:,.0f} GST."
                    ),
                }
        else:
            pending_for_fuzzy.append((p_idx, p_row))

    # Pass 2: Typo-based Fuzzy Matching against remaining unused GSTR-2B rows of same GSTIN
    for p_idx, p_row in pending_for_fuzzy:
        best_match: Optional[Tuple[int, float]] = None
        p_norm = p_row["normalized_invoice"]
        p_canon = _ocr_canonical(p_row["invoice_number"])

        for g_idx in g2b_by_gstin.get(p_row["supplier_gstin"], []):
            if g_idx in used_g2b_indices:
                continue
            g_row = gstr2b_rows[g_idx]
            g_norm = g_row["normalized_invoice"]
            g_canon = _ocr_canonical(g_row["invoice_number"])

            seq_score = SequenceMatcher(None, p_norm, g_norm).ratio()
            if p_canon == g_canon:
                score = max(seq_score, 0.94)
            else:
                score = seq_score

            if score >= 0.78 and (best_match is None or score > best_match[1]):
                best_match = (g_idx, score)

        if best_match is not None:
            g_idx, score = best_match
            used_g2b_indices.add(g_idx)
            g_row = gstr2b_rows[g_idx]
            total_g2b_gst += g_row["gst_amount"]

            gst_diff = round(p_row["gst_amount"] - g_row["gst_amount"], 2)
            val_diff = abs(p_row["taxable_value"] - g_row["taxable_value"])

            if val_diff <= TOLERANCE_INR and abs(gst_diff) <= TOLERANCE_INR:
                fuzzy_count += 1
                preliminary_results[p_idx] = {
                    "record_id": f"REC-{p_idx + 1:03d}",
                    "supplier_name": p_row["supplier_name"],
                    "supplier_gstin": p_row["supplier_gstin"],
                    "supplier_email": p_row["supplier_email"],
                    "invoice_number": p_row["invoice_number"],
                    "invoice_date": p_row["invoice_date"],
                    "gstr2b_invoice_number": g_row["invoice_number"],
                    "gstr2b_invoice_date": g_row["invoice_date"],
                    "books_taxable_value": p_row["taxable_value"],
                    "gstr2b_taxable_value": g_row["taxable_value"],
                    "books_gst": p_row["gst_amount"],
                    "gstr2b_gst": g_row["gst_amount"],
                    "tax_difference": 0.0,
                    "match_status": "Fuzzy Matched",
                    "similarity_score": round(score, 2),
                    "potential_itc_exposure": 0.0,
                    "recommended_action": f"Verify invoice number typo ('{p_row['invoice_number']}' vs GSTR-2B '{g_row['invoice_number']}') and update purchase register.",
                    "details": f"Matched by supplier GSTIN, identical tax amount (₹{g_row['gst_amount']:,.0f}), and {round(score * 100)}% invoice number similarity.",
                }
            else:
                mismatch_count += 1
                exposure = round(max(0.0, gst_diff), 2)
                abs_diff = round(abs(gst_diff), 2)
                total_itc_exposure += exposure
                total_tax_difference += abs_diff
                preliminary_results[p_idx] = {
                    "record_id": f"REC-{p_idx + 1:03d}",
                    "supplier_name": p_row["supplier_name"],
                    "supplier_gstin": p_row["supplier_gstin"],
                    "supplier_email": p_row["supplier_email"],
                    "invoice_number": p_row["invoice_number"],
                    "invoice_date": p_row["invoice_date"],
                    "gstr2b_invoice_number": g_row["invoice_number"],
                    "gstr2b_invoice_date": g_row["invoice_date"],
                    "books_taxable_value": p_row["taxable_value"],
                    "gstr2b_taxable_value": g_row["taxable_value"],
                    "books_gst": p_row["gst_amount"],
                    "gstr2b_gst": g_row["gst_amount"],
                    "tax_difference": abs_diff,
                    "match_status": "Value Mismatch",
                    "similarity_score": round(score, 2),
                    "potential_itc_exposure": exposure,
                    "recommended_action": "Rectify invoice number typo and reconcile tax variance with supplier.",
                    "details": f"Fuzzy invoice match ({p_row['invoice_number']} vs {g_row['invoice_number']}) with ₹{abs_diff:,.0f} GST difference.",
                }
        else:
            missing_count += 1
            exposure = round(p_row["gst_amount"], 2)
            total_itc_exposure += exposure
            total_tax_difference += exposure
            preliminary_results[p_idx] = {
                "record_id": f"REC-{p_idx + 1:03d}",
                "supplier_name": p_row["supplier_name"],
                "supplier_gstin": p_row["supplier_gstin"],
                "supplier_email": p_row["supplier_email"],
                "invoice_number": p_row["invoice_number"],
                "invoice_date": p_row["invoice_date"],
                "gstr2b_invoice_number": "Not Found",
                "gstr2b_invoice_date": "-",
                "books_taxable_value": p_row["taxable_value"],
                "gstr2b_taxable_value": 0.0,
                "books_gst": p_row["gst_amount"],
                "gstr2b_gst": 0.0,
                "tax_difference": exposure,
                "match_status": "Missing",
                "similarity_score": 0.0,
                "potential_itc_exposure": exposure,
                "recommended_action": "Hold ITC claim and send GSTR-1 filing reminder notice to supplier.",
                "details": f"Invoice {p_row['invoice_number']} (₹{exposure:,.0f} GST) is recorded in Purchase Register but missing from GSTR-2B.",
            }

    for idx in range(len(purchase_rows)):
        records.append(preliminary_results[idx])

    suppliers = _build_supplier_summaries(records)
    total_itc_exposure = round(total_itc_exposure, 2)
    total_tax_difference = round(total_tax_difference, 2)
    total_books_gst = round(total_books_gst, 2)
    total_g2b_gst = round(total_g2b_gst, 2)
    mismatch_total = fuzzy_count + missing_count + duplicate_count + mismatch_count

    summary = {
        "is_demo": is_demo,
        "total_records": len(records),
        "gstr2b_records": len(gstr2b_rows),
        "exact_matches": exact_count,
        "fuzzy_matches": fuzzy_count,
        "missing_invoices": missing_count,
        "duplicate_invoices": duplicate_count,
        "value_mismatches": mismatch_count,
        "total_mismatches": mismatch_total,
        "pending_supplier_actions": sum(
            1 for s in suppliers if s["potential_itc_exposure"] > 0 or s["fuzzy_matches"] > 0
        ),
        "potential_itc_at_risk": total_itc_exposure,
        "total_tax_difference": total_tax_difference,
        "total_books_gst": total_books_gst,
        "total_gstr2b_gst": total_g2b_gst,
    }

    return {
        "summary": summary,
        "records": records,
        "suppliers": suppliers,
        "schema": EXPECTED_CSV_SCHEMA,
    }


def reconcile_demo_dataset() -> Dict[str, Any]:
    """Run deterministic reconciliation on the bundled synthetic demo CSV files."""
    purchase_path = DATA_DIR / "demo_purchase_register.csv"
    gstr2b_path = DATA_DIR / "demo_gstr2b.csv"
    with purchase_path.open("r", encoding="utf-8") as pf:
        purchase_csv = pf.read()
    with gstr2b_path.open("r", encoding="utf-8") as gf:
        gstr2b_csv = gf.read()
    return reconcile_csv_contents(purchase_csv, gstr2b_csv, is_demo=True)


@tool(
    name="reconcile_gst_invoices",
    description="Deterministically reconcile a Purchase Register CSV against a GSTR-2B CSV (or the synthetic demo dataset) and compute exact ITC exposure.",
)
def reconcile_gst_invoices(
    purchase_csv: Optional[str] = None,
    gstr2b_csv: Optional[str] = None,
) -> Dict[str, Any]:
    """IBM watsonx Orchestrate tool entrypoint for GST invoice reconciliation."""
    if purchase_csv and gstr2b_csv:
        return reconcile_csv_contents(purchase_csv, gstr2b_csv, is_demo=False)
    return reconcile_demo_dataset()
