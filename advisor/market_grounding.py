"""Real-time hyper-local market & price grounding for rural micro-enterprises."""

import json
import logging
import os
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Fallback regional benchmarks when live web/Gemini search is unavailable
REGIONAL_BENCHMARKS = {
    "dairy": {
        "punjab": "Buffalo milk procurement ~₹58–₹68/L (Verka/local); green fodder ~₹180–₹240/day per animal.",
        "uttar pradesh": "Buffalo milk ~₹52–₹62/L (Parag/local dairies); dry fodder spikes in May–June.",
        "rajasthan": "Milk procurement ~₹50–₹60/L (Saras/local); water & summer cooling add ~8% cost.",
        "default": "Typical rural milk price ₹50–₹65/L; feed & fodder take 45%–55% of gross dairy revenue.",
    },
    "grocery": {
        "default": "Rural kirana gross margin averages 12%–18% on staples and 20%–25% on FMCG/snacks.",
    },
    "tailoring": {
        "default": "Basic stitching ₹150–₹400/garment; school uniform & wedding batches drive 60% of annual profit.",
    },
    "poultry": {
        "default": "Broiler farm-gate ~₹95–₹125/kg; feed accounts for ~65%–70% of recurring cost.",
    },
    "food_processing": {
        "default": "Value-added agro/food packs yield 22%–35% gross margin; FSSAI basic registration costs ₹100/year.",
    },
    "agriculture": {
        "default": "Direct mandi/FPO aggregation improves net realization by 8%–15% over village middlemen.",
    },
    "handicraft": {
        "default": "Direct exhibition/ONDC/SHG cluster sales capture 25%–40% higher margin than local traders.",
    },
}


def _gemini_grounded_lookup(business_idea: str, sector: str, location: str) -> dict[str, Any] | None:
    """Use Gemini with Google Search grounding to fetch real-time local prices & demand."""
    api_key = getattr(settings, "GEMINI_API_KEY", "") or os.getenv("GEMINI_API_KEY", "")
    if not api_key or not location:
        return None

    model = getattr(settings, "GEMINI_MODEL", "") or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    prompt = (
        f"Provide hyper-local market & price grounding for a rural micro-enterprise: '{business_idea or sector}' "
        f"in {location}, India.\n"
        "Use live search to ground current local rates/prices, local buyer channels/mandis/cooperatives, "
        "and local competition or cost drivers.\n"
        "Return ONLY valid JSON with keys:\n"
        '{"local_prices": "1-2 sentences with real local ₹ rates/prices", '
        '"buyer_channels": "1 sentence on local mandis, cooperatives, or buyers in that district/state", '
        '"competition_note": "1 sentence on local competition or margin reality"}'
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600},
    }

    try:
        resp = requests.post(url, json=payload, timeout=12)
        if resp.status_code != 200:
            return None
        data = resp.json()
        candidates = data.get("candidates", [])
        if not candidates:
            return None
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if "text" in p).strip()
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:].strip()
        parsed = json.loads(text)
        if isinstance(parsed, dict) and parsed.get("local_prices"):
            grounding_meta = candidates[0].get("groundingMetadata", {})
            queries = grounding_meta.get("webSearchQueries", [])
            return {
                "source": "live_web",
                "source_label": "Live Web Grounded",
                "location": location,
                "local_prices": parsed.get("local_prices", ""),
                "buyer_channels": parsed.get("buyer_channels", ""),
                "competition_note": parsed.get("competition_note", ""),
                "search_queries": queries[:2],
            }
    except Exception as exc:
        logger.warning("Gemini search grounding failed: %s", exc)
    return None


def fetch_hyperlocal_market_data(
    business_idea: str,
    sector: str,
    village: str = "",
    district: str = "",
    state: str = "",
) -> dict[str, Any]:
    """Fetch live hyper-local market & price data, falling back to regional benchmarks."""
    location = ", ".join(p for p in [village, district, state] if p) or "Rural India"

    live = _gemini_grounded_lookup(business_idea, sector, location)
    if live:
        return live

    sec_key = (sector or "other").lower()
    state_key = (state or "").strip().lower()
    sec_map = REGIONAL_BENCHMARKS.get(sec_key, {})
    price_note = sec_map.get(state_key) or sec_map.get(
        "default",
        "Verify local input & selling rates in your block market before committing capital.",
    )

    return {
        "source": "regional_benchmark",
        "source_label": "Regional Benchmark",
        "location": location,
        "local_prices": price_note,
        "buyer_channels": f"Sell directly to households, village haats, and block-level buyers around {district or state or 'your area'} to avoid middleman cuts.",
        "competition_note": "Differentiate on credit discipline, consistent quality, and reliable doorstep/local availability.",
        "search_queries": [],
    }
