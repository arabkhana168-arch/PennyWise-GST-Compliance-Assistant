"""GST Knowledge Base lookup and search tool."""

import json
from typing import Any, Dict, List, Optional

try:
    from ibm_watsonx_orchestrate.agent_builder.tools import tool
except Exception:  # pragma: no cover
    def tool(*args, **kwargs):
        def decorator(fn):
            return fn
        return decorator

from config import DATA_DIR


def get_knowledge_base() -> Dict[str, Any]:
    path = DATA_DIR / "gst_knowledge_base.json"
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def search_gst_knowledge_base(
    query: str = "",
    category: Optional[str] = None,
) -> Dict[str, Any]:
    """Search knowledge articles and FAQs by keyword and optional category."""
    kb = get_knowledge_base()
    q = (query or "").strip().lower()
    cat = (category or "").strip()

    articles: List[Dict[str, Any]] = []
    for art in kb.get("articles", []):
        if cat and cat != "All" and art.get("category", "").lower() != cat.lower():
            continue
        if q:
            haystack = " ".join(
                [art.get("title", ""), art.get("summary", ""), art.get("content", ""), art.get("category", "")]
            ).lower()
            if not any(term in haystack for term in q.split()):
                continue
        articles.append(art)

    faqs: List[Dict[str, str]] = []
    for faq in kb.get("faqs", []):
        if q:
            haystack = f"{faq.get('q', '')} {faq.get('a', '')}".lower()
            if not any(term in haystack for term in q.split()):
                continue
        faqs.append(faq)

    return {
        "disclaimer": kb.get("disclaimer"),
        "categories": kb.get("categories", []),
        "articles": articles,
        "faqs": faqs,
        "total_results": len(articles) + len(faqs),
    }


@tool(
    name="search_gst_knowledge_base",
    description="Search PennyWise's curated GST Knowledge Base for articles and FAQs on ITC, GSTR-2B, GSTR-1, GSTR-3B, E-Way Bill, and Reconciliation.",
)
def wxo_search_gst_knowledge_base(
    query: str = "",
    category: Optional[str] = None,
) -> Dict[str, Any]:
    """IBM watsonx Orchestrate @tool wrapper for search_gst_knowledge_base."""
    return search_gst_knowledge_base(query=query, category=category)
