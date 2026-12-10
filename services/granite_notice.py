"""IBM watsonx.ai / Granite Notice Generator with localized English, Bengali, and Hindi support."""

from typing import Any, Dict
import requests
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator

from config import settings


def _build_deterministic_notice(
    business: Dict[str, Any],
    supplier: Dict[str, Any],
    invoice: Dict[str, Any],
    language: str,
) -> Dict[str, str]:
    """Generate a clean, accurate localized notice grounded strictly in verified invoice data."""
    b_name = business.get("name", "Our Business")
    b_gstin = business.get("gstin", "N/A")
    s_name = supplier.get("supplier_name", "Valued Supplier")
    s_gstin = supplier.get("supplier_gstin", "N/A")
    inv_no = invoice.get("invoice_number", "N/A")
    inv_date = invoice.get("invoice_date", "N/A")
    books_val = f"₹{float(invoice.get('books_taxable_value', 0)):,.2f}"
    books_gst = f"₹{float(invoice.get('books_gst', 0)):,.2f}"
    g2b_gst = f"₹{float(invoice.get('gstr2b_gst', 0)):,.2f}"
    exposure = f"₹{float(invoice.get('potential_itc_exposure', 0)):,.2f}"
    status = invoice.get("match_status", "Discrepancy")
    action = invoice.get("recommended_action", "Please verify and update your GSTR-1 filing.")

    if language == "Bengali":
        subject = f"GST ইনভয়েস ও GSTR-2B অমিল সংক্রান্ত বিজ্ঞপ্তি — ইনভয়েস {inv_no}"
        body = (
            f"প্রিয় {s_name} (GSTIN: {s_gstin}),\n\n"
            f"{b_name} (GSTIN: {b_gstin})-এর পক্ষ থেকে শুভেচ্ছা জানাই।\n\n"
            f"আমাদের পারচেজ রেজিস্টার এবং GSTR-2B মিলিয়ে দেখার সময় নিম্নলিখিত ইনভয়েসটিতে একটি GST অসঙ্গতি লক্ষ্য করা গেছে:\n"
            f"• ইনভয়েস নম্বর: {inv_no}\n"
            f"• ইনভয়েস তারিখ: {inv_date}\n"
            f"• আমাদের খাতায় করযোগ্য মূল্য (Taxable Value): {books_val}\n"
            f"• আমাদের খাতায় GST পরিমাণ: {books_gst}\n"
            f"• GSTR-2B অনুযায়ী GST পরিমাণ: {g2b_gst}\n"
            f"• মিলের অবস্থা: {status}\n"
            f"• সম্ভাব্য ITC ঝুঁকি: {exposure}\n\n"
            f"অনুরোধকৃত পদক্ষেপ: {action}\n\n"
            f"আসন্ন GSTR-1 / IFF জমা দেওয়ার নির্ধারিত তারিখের আগে অনুগ্রহ করে বিষয়টি যাচাই ও সংশোধন করে আমাদের জানান, যাতে সময়মতো ইনপুট ট্যাক্স ক্রেডিট (ITC) সমন্বয় করা যায়।\n\n"
            f"বিনীত,\n"
            f"{business.get('owner_name', 'Business Owner')}\n"
            f"{b_name}\n"
            f"(সম্মতি সহায়তা: PennyWise GST Intelligence)"
        )
    elif language == "Hindi":
        subject = f"GST चालान एवं GSTR-2B मिलान विसंगति सूचना — चालान {inv_no}"
        body = (
            f"प्रिय {s_name} (GSTIN: {s_gstin}),\n\n"
            f"{b_name} (GSTIN: {b_gstin}) की ओर से नमस्कार।\n\n"
            f"हमारे परचेज़ रजिस्टर और GSTR-2B के मिलान (Reconciliation) के दौरान निम्नलिखित चालान में विसंगति पाई गई है:\n"
            f"• चालान संख्या: {inv_no}\n"
            f"• चालान तिथि: {inv_date}\n"
            f"• बही-खाते में कर योग्य मूल्य (Taxable Value): {books_val}\n"
            f"• बही-खाते में GST राशि: {books_gst}\n"
            f"• GSTR-2B में प्रदर्शित GST राशि: {g2b_gst}\n"
            f"• मिलान स्थिति: {status}\n"
            f"• संभावित ITC जोखिम: {exposure}\n\n"
            f"आवश्यक कार्रवाई: {action}\n\n"
            f"कृपया आगामी GSTR-1 / IFF नियत तिथि से पहले इस विवरण की जांच कर आवश्यक संशोधन करें ताकि हमारा इनपुट टैक्स क्रेडिट (ITC) सुरक्षित रह सके।\n\n"
            f"भवदीय,\n"
            f"{business.get('owner_name', 'Business Owner')}\n"
            f"{b_name}\n"
            f"(अनुपालन सहायता: PennyWise GST Intelligence)"
        )
    else:
        subject = f"GST Compliance & GSTR-2B Discrepancy Notice — Invoice {inv_no}"
        body = (
            f"Dear {s_name} (GSTIN: {s_gstin}),\n\n"
            f"Greetings from {b_name} (GSTIN: {b_gstin}).\n\n"
            f"During our Purchase Register vs. GSTR-2B reconciliation, we identified the following GST compliance discrepancy:\n"
            f"• Invoice Number: {inv_no}\n"
            f"• Invoice Date: {inv_date}\n"
            f"• Books Taxable Value: {books_val}\n"
            f"• Books GST Amount: {books_gst}\n"
            f"• GSTR-2B GST Amount: {g2b_gst}\n"
            f"• Reconciliation Status: {status}\n"
            f"• Potential ITC Exposure: {exposure}\n\n"
            f"Requested Action: {action}\n\n"
            f"Kindly review this discrepancy and upload/amend the invoice in your upcoming GSTR-1 / IFF filing before the due date, and share confirmation with our accounts team.\n\n"
            f"Sincerely,\n"
            f"{business.get('owner_name', 'Business Owner')}\n"
            f"{b_name}\n"
            f"(Prepared with PennyWise GST Compliance Assistant)"
        )

    return {"subject": subject, "body": body}


def generate_supplier_notice(
    business: Dict[str, Any],
    supplier: Dict[str, Any],
    invoice: Dict[str, Any],
    language: str = "English",
) -> Dict[str, Any]:
    """
    Generate a supplier notice using IBM watsonx.ai / Granite when configured,
    or clearly labeled template fallback when Granite API credentials are not set.
    """
    lang = language if language in ("English", "Bengali", "Hindi") else "English"
    fallback = _build_deterministic_notice(business, supplier, invoice, lang)

    if not settings.has_granite_credentials:
        return {
            "subject": fallback["subject"],
            "body": fallback["body"],
            "language": lang,
            "generator_mode": "template_demo",
            "model_id": settings.granite_model_id,
            "requires_configuration": True,
            "notice_banner": (
                "IBM watsonx.ai / Granite credentials (WATSONX_API_KEY, WATSONX_PROJECT_ID) are not configured. "
                "Generated using verified deterministic compliance template."
            ),
        }

    prompt = (
        f"You are PennyWise, a professional Indian GST compliance assistant for MSMEs. "
        f"Write a polite, firm, formal supplier GST discrepancy notice strictly in {lang} language. "
        f"Use ONLY the exact figures below—do not invent any numbers, GSTINs, or legal penalties.\n\n"
        f"Buyer Business: {business.get('name')} (GSTIN: {business.get('gstin')})\n"
        f"Supplier: {supplier.get('supplier_name')} (GSTIN: {supplier.get('supplier_gstin')})\n"
        f"Invoice Number: {invoice.get('invoice_number')}\n"
        f"Invoice Date: {invoice.get('invoice_date')}\n"
        f"Books Taxable Value: ₹{float(invoice.get('books_taxable_value', 0)):,.2f}\n"
        f"Books GST: ₹{float(invoice.get('books_gst', 0)):,.2f}\n"
        f"GSTR-2B GST: ₹{float(invoice.get('gstr2b_gst', 0)):,.2f}\n"
        f"Issue Status: {invoice.get('match_status')}\n"
        f"Potential ITC at Risk: ₹{float(invoice.get('potential_itc_exposure', 0)):,.2f}\n"
        f"Recommended Action: {invoice.get('recommended_action')}\n"
    )

    try:
        auth = IAMAuthenticator(apikey=settings.watsonx_api_key)
        token = auth.token_manager.get_token()
        endpoint = f"{settings.watsonx_url.rstrip('/')}/ml/v1/text/generation?version=2024-05-01"
        payload = {
            "model_id": settings.granite_model_id,
            "project_id": settings.watsonx_project_id,
            "input": prompt,
            "parameters": {
                "decoding_method": "greedy",
                "max_new_tokens": 550,
                "temperature": 0.2,
            },
        }
        resp = requests.post(
            endpoint,
            json=payload,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            timeout=25,
        )
        resp.raise_for_status()
        data = resp.json()
        generated = ((data.get("results") or [{}])[0]).get("generated_text", "").strip()
        if not generated:
            raise ValueError("Empty text returned from IBM Granite model.")
        return {
            "subject": fallback["subject"],
            "body": generated,
            "language": lang,
            "generator_mode": "ibm_granite_live",
            "model_id": settings.granite_model_id,
            "requires_configuration": False,
            "notice_banner": f"Generated live using IBM watsonx.ai ({settings.granite_model_id}).",
        }
    except Exception as exc:
        return {
            "subject": fallback["subject"],
            "body": fallback["body"],
            "language": lang,
            "generator_mode": "template_fallback_on_error",
            "model_id": settings.granite_model_id,
            "requires_configuration": False,
            "notice_banner": f"IBM Granite API call failed ({exc}); fell back to verified deterministic template.",
        }
