"""Conversational AI intake, extraction, and hyper-local advisory engine."""

import json
import logging
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Any

import requests
from django.conf import settings

from .market_grounding import fetch_hyperlocal_market_data
from .structuring import build_structuring_snapshot

logger = logging.getLogger(__name__)

VALID_SECTORS = {
    "dairy",
    "grocery",
    "agriculture",
    "tailoring",
    "handicraft",
    "poultry",
    "food_processing",
    "other",
}

DEFAULT_FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
]


def _model_candidates() -> list[str]:
    primary = getattr(settings, "GEMINI_MODEL", "") or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    fallbacks = getattr(settings, "GEMINI_FALLBACK_MODELS", None) or DEFAULT_FALLBACK_MODELS
    ordered: list[str] = []
    for m in [primary, *fallbacks]:
        if m and m not in ordered:
            ordered.append(m)
    return ordered


def _parse_json_response(data: dict[str, Any]) -> dict[str, Any] | None:
    candidates = data.get("candidates", [])
    if not candidates:
        return None
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if "text" in p).strip()
    if not text:
        return None
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    return json.loads(text)


def _call_gemini(prompt: str) -> dict[str, Any] | None:
    api_key = getattr(settings, "GEMINI_API_KEY", "") or os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        return None

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 1200,
            "responseMimeType": "application/json",
        },
    }

    for model in _model_candidates():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=18)
            if resp.status_code == 200:
                parsed = _parse_json_response(resp.json())
                if isinstance(parsed, dict):
                    return parsed
        except Exception as exc:
            logger.warning("Gemini call failed on %s: %s", model, exc)
    return None


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        cleaned = str(val).replace(",", "").replace("₹", "").strip()
        d = Decimal(cleaned)
        return d if d >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def _apply_extracted_fields(session, extracted: dict[str, Any]) -> None:
    if not isinstance(extracted, dict):
        return

    for str_field in ("business_idea", "village", "district", "state"):
        val = extracted.get(str_field)
        if isinstance(val, str) and val.strip():
            setattr(session, str_field, val.strip()[:180])

    sector = extracted.get("sector")
    if isinstance(sector, str) and sector.strip().lower() in VALID_SECTORS:
        session.sector = sector.strip().lower()

    for dec_field in (
        "own_capital",
        "total_setup_cost",
        "expected_monthly_sales",
        "monthly_operating_costs",
        "annual_interest_rate",
    ):
        d = _to_decimal(extracted.get(dec_field))
        if d is not None:
            setattr(session, dec_field, d)

    tenure = extracted.get("loan_tenure_months")
    if tenure is not None:
        try:
            t = int(tenure)
            if 3 <= t <= 120:
                session.loan_tenure_months = t
        except (TypeError, ValueError):
            pass

    if session.business_idea:
        loc = session.district or session.village or session.state
        session.title = f"{session.business_idea}" + (f" · {loc}" if loc else "")


def _parse_indian_amount(token: str, unit: str) -> Decimal | None:
    try:
        num = Decimal(token.replace(",", ""))
    except InvalidOperation:
        return None
    u = unit.lower()
    if u in ("lakh", "lakhs", "lac", "lacs", "l"):
        return num * Decimal("100000")
    if u in ("k", "thousand"):
        return num * Decimal("1000")
    return num


def _heuristic_extract(text: str, session) -> dict[str, Any]:
    """Lightweight offline extraction when Gemini API key is not configured."""
    lower = text.lower()
    extracted: dict[str, Any] = {}

    sector_keywords = {
        "dairy": ["dairy", "milk", "buffalo", "cow", "ghee", "paneer"],
        "grocery": ["kirana", "grocery", "general store", "shop", "ration"],
        "tailoring": ["tailor", "stitching", "boutique", "garment", "sewing"],
        "poultry": ["poultry", "chicken", "egg", "broiler", "fish", "fishery"],
        "food_processing": ["pickle", "papad", "flour", "atta", "chakki", "bakery", "snack", "food"],
        "handicraft": ["handicraft", "pottery", "weaving", "bamboo", "artisan"],
        "agriculture": ["farm", "seed", "fertilizer", "mushroom", "polyhouse", "vegetable", "agri"],
    }
    for sec, words in sector_keywords.items():
        if any(w in lower for w in words):
            extracted["sector"] = sec
            if not session.business_idea:
                extracted["business_idea"] = text.strip()[:80].split(".")[0]
            break

    # Extract location patterns like "in Nabha, Patiala, Punjab" or "in <Place>"
    loc_match = re.search(r"\bin\s+([A-Za-z\s,]{3,60}?)(?:\.|,?\s+(?:i|with|and|my|have|need|expect)|$)", text, re.IGNORECASE)
    if loc_match:
        parts = [p.strip() for p in loc_match.group(1).split(",") if p.strip()]
        if len(parts) == 1:
            extracted["district"] = parts[0]
        elif len(parts) == 2:
            extracted["district"], extracted["state"] = parts[0], parts[1]
        elif len(parts) >= 3:
            extracted["village"], extracted["district"], extracted["state"] = parts[0], parts[1], parts[2]

    # Extract contextual amounts clause-by-clause (without splitting numbers like 40,000)
    amt_pattern = r"(?:rs\.?|₹)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|k|thousand|l)?\b"
    clauses = re.split(r"(?<!\d)\.(?!\d)|[;\n]|,(?!\d)|\band\b", lower)
    for clause in clauses:
        match = re.search(amt_pattern, clause)
        if not match:
            continue
        val = _parse_indian_amount(match.group(1), match.group(2) or "")
        if val is None or val <= 0:
            continue
        if any(k in clause for k in ("setup", "total cost", "investment", "need to start", "needs")):
            extracted["total_setup_cost"] = str(val)
        elif any(k in clause for k in ("own", "have", "saving", "pocket", "my capital")):
            extracted["own_capital"] = str(val)
        elif any(k in clause for k in ("sale", "revenue", "income", "earn")):
            extracted["expected_monthly_sales"] = str(val)
        elif any(k in clause for k in ("expense", "cost", "feed", "rent", "operating", "spend")):
            extracted["monthly_operating_costs"] = str(val)

    return extracted


def _default_hyperlocal(session, snapshot: dict[str, Any]) -> dict[str, Any]:
    loc = ", ".join(p for p in [session.village, session.district, session.state] if p) or "your local area"
    idea = session.business_idea or "your micro-enterprise"
    sector_tips = {
        "dairy": (
            f"Steady daily demand in {loc} via local households, tea stalls, and cooperative milk collection centers.",
            "Summer heat and green-fodder price spikes can squeeze margins by 15%–20%.",
            "Lock in local dry-fodder/silage in bulk during harvest and sell value-added paneer/ghee directly.",
        ),
        "grocery": (
            f"High repeat footfall in {loc}; essentials and daily-use packs drive consistent cash turnover.",
            "Credit (udhaar) build-up and festive inventory overstocking can freeze working capital.",
            "Keep 70% of shelf space in fast-moving staples and cap informal credit to 7-day cycles.",
        ),
        "tailoring": (
            f"Consistent demand in {loc} around school uniforms, daily alterations, and wedding/festival seasons.",
            "Off-season months (post-harvest/monsoon) can see 30% lower stitching orders.",
            "Bundle school/uniform contracts before term starts to stabilize lean-month cash flow.",
        ),
    }
    demand, risk, tip = sector_tips.get(
        session.sector,
        (
            f"Local demand for {idea} in {loc} depends on reliable quality and proximity to village/mandi buyers.",
            "Seasonal cash-flow dips and input price swings can strain fixed monthly EMIs.",
            "Keep at least 1 month of operating expenses in reserve before taking full debt.",
        ),
    )
    actions = [
        "Verify actual local supplier/mandi rates in your block before locking equipment spend.",
        "Keep loan EMI under 40% of monthly operating profit so household cash flow stays safe.",
    ]
    if snapshot.get("matched_schemes"):
        actions.append(f"Check eligibility for {snapshot['matched_schemes'][0]['name']} at your nearest rural bank/CSC.")
    return {
        "local_demand": demand,
        "seasonal_risk": risk,
        "cost_saving_tip": tip,
        "next_actions": actions,
    }


def _build_offline_reply(session, snapshot: dict[str, Any]) -> str:
    missing = snapshot.get("missing", [])
    if not snapshot.get("ready"):
        asked = ", ".join(missing[:3])
        return (
            f"Got it! To structure the finances for {session.business_idea or 'your business'}, "
            f"please share your **{asked}** (for example: *'I have ₹40,000, total setup needs ₹1,20,000, "
            f"expected monthly sales ₹35,000, and monthly expenses ₹15,000'*)."
        )

    rec = next((s for s in snapshot["scenarios"] if s["key"] == "recommended"), snapshot["scenarios"][0])
    return (
        f"Here is your live financial structure for **{session.business_idea or 'your plan'}**:\n\n"
        f"- **Verdict**: {snapshot['verdict']} (Readiness {snapshot['readiness_score']}/100)\n"
        f"- **Capital Gap**: ₹{snapshot['capital_gap']:,} (Setup ₹{snapshot['total_setup_cost']:,} − Own ₹{snapshot['own_capital']:,})\n"
        f"- **Recommended Loan**: ₹{rec['loan']:,} → EMI **₹{rec['emi']:,}/mo**, leaving **₹{rec['net_monthly_income']:,}/mo** net income.\n\n"
        f"{snapshot['verdict_note']} Ask me any *'what if'* question (e.g. lower sales, shorter loan, or scheme documents)."
    )


OFF_TOPIC_PATTERNS = (
    r"\b(python|javascript|java|c\+\+|html|css|sql|react|django|leetcode|coding|program|algorithm)\b",
    r"\b(cricket|ipl|football|fifa|movie|song|lyrics|netflix|anime|pubg|bgmi|game)\b",
    r"\b(poem|essay|joke|shayar|shayari|horoscope|astrology|girlfriend|boyfriend|crush|love letter)\b",
    r"\b(bitcoin|crypto|ethereum|nft|homework|exam|syllabus)\b",
)

DOMAIN_KEYWORDS = (
    "business", "shop", "store", "dairy", "milk", "buffalo", "cow", "kirana", "tailor",
    "farm", "agri", "poultry", "handicraft", "loan", "emi", "capital", "profit", "sales",
    "cost", "expense", "subsidy", "mudra", "pmegp", "pmfme", "kcc", "bank", "village",
    "district", "rupee", "rs", "₹", "lakh", "income", "margin", "setup", "investment",
)

GREETING_WORDS = {"hi", "hello", "hey", "namaste", "namaskar", "hii", "hlo", "good morning", "good evening"}
SMALL_TALK_PATTERNS = (
    r"^(hi+|hello+|hey+|namaste|namaskar|hlo)\b",
    r"\b(how are you|how r u|kaise ho|kya haal|what can you do|who are you|help me)\b",
)


def _match_small_talk(text: str) -> str | None:
    lower = text.lower().strip("!.,? ")
    has_numbers = bool(re.search(r"\d", lower))
    has_domain = any(k in lower for k in DOMAIN_KEYWORDS)
    if has_numbers or has_domain:
        return None

    if lower in GREETING_WORDS or any(re.search(pat, lower) for pat in SMALL_TALK_PATTERNS):
        if any(w in lower for w in ("how are you", "how r u", "kaise ho", "kya haal")):
            return (
                "I'm doing great, thank you for asking! Ready whenever you are. "
                "What kind of rural business are you thinking of starting, and in which village or district?"
            )
        if any(w in lower for w in ("what can you do", "who are you", "help")):
            return (
                "I'm GramVikas AI — your rural business & financial structuring assistant. "
                "Tell me your business idea, location, own capital, setup cost, and expected monthly sales/expenses, "
                "and I'll build your safe EMI plan, gap-matched funding options, and a 1-page bank dossier."
            )
        return (
            "Namaste! Tell me what rural business you want to start or grow, your village/district, "
            "and your rough capital & expected monthly sales."
        )
    return None


def _is_off_topic(text: str, session) -> bool:
    lower = text.lower().strip()
    if len(re.sub(r"[^a-z0-9\u0900-\u097f\u0a00-\u0a7f]", "", lower)) < 2:
        return True
    if any(k in lower for k in DOMAIN_KEYWORDS):
        return False
    if any(re.search(pat, lower) for pat in OFF_TOPIC_PATTERNS):
        return True
    # If no business plan is active yet and the message has no digits, no domain words, and no "in <place>", block it at 0 tokens
    has_digits = bool(re.search(r"\d", lower))
    has_location_phrase = bool(re.search(r"\bin\s+[a-z]{3,}", lower))
    if not session.business_idea and not has_digits and not has_location_phrase and len(lower.split()) >= 3:
        return True
    return False


def process_chat_turn(session, user_message: str) -> dict[str, Any]:
    """Process one conversational turn: guard off-topic input, extract fields, recalculate structure, generate AI reply."""
    user_message = (user_message or "").strip()[:600]

    small_talk_reply = _match_small_talk(user_message)
    if small_talk_reply:
        snapshot = session.structuring_snapshot or build_structuring_snapshot(session)
        insights = session.hyperlocal_insights or _default_hyperlocal(session, snapshot)
        return {
            "reply": small_talk_reply,
            "snapshot": snapshot,
            "insights": insights,
        }

    if _is_off_topic(user_message, session):
        snapshot = session.structuring_snapshot or build_structuring_snapshot(session)
        insights = session.hyperlocal_insights or _default_hyperlocal(session, snapshot)
        return {
            "reply": (
                "I'm GramVikas AI — I only help with rural business planning, financial structuring, "
                "safe EMI calculations, and local market/scheme guidance. Share your business idea or numbers to continue!"
            ),
            "snapshot": snapshot,
            "insights": insights,
        }

    history = list(session.messages.order_by("-created_at")[:6])
    history.reverse()
    history_text = "\n".join(f"{m.role.upper()}: {m.content}" for m in history)

    current_state = {
        "business_idea": session.business_idea,
        "sector": session.sector,
        "village": session.village,
        "district": session.district,
        "state": session.state,
        "own_capital": str(session.own_capital) if session.own_capital is not None else None,
        "total_setup_cost": str(session.total_setup_cost) if session.total_setup_cost is not None else None,
        "expected_monthly_sales": str(session.expected_monthly_sales) if session.expected_monthly_sales is not None else None,
        "monthly_operating_costs": str(session.monthly_operating_costs) if session.monthly_operating_costs is not None else None,
        "loan_tenure_months": session.loan_tenure_months,
        "annual_interest_rate": str(session.annual_interest_rate),
    }

    prompt = f"""You are GramVikas AI, a hyper-local rural micro-enterprise business advisor and financial structuring assistant in India.
Your job:
1. Extract any business, location, or plain-English financial numbers from the user's message.
2. Give concise, practical, jargon-free advice grounded in their exact numbers and location.
3. Never use technical jargon like "variable cost ratio". Speak in rupees (₹), monthly sales, monthly expenses, EMI, and safe profit.
4. Respond in the same language the user uses (English, Hindi, Hinglish, Punjabi, etc.).
5. If the user asks anything unrelated to rural business, micro-enterprise planning, or financial structuring, politely decline in 1 sentence and redirect them to their business plan.

Current known session data:
{json.dumps(current_state, indent=2)}

Recent conversation:
{history_text or "(new conversation)"}

Latest user message:
{user_message}

Return STRICT JSON with this exact schema:
{{
  "extracted": {{
    "business_idea": "string or null",
    "sector": "one of dairy|grocery|agriculture|tailoring|handicraft|poultry|food_processing|other or null",
    "village": "string or null",
    "district": "string or null",
    "state": "string or null",
    "own_capital": number_or_null,
    "total_setup_cost": number_or_null,
    "expected_monthly_sales": number_or_null,
    "monthly_operating_costs": number_or_null,
    "loan_tenure_months": integer_or_null,
    "annual_interest_rate": number_or_null
  }},
  "reply": "Concise 2-4 sentence conversational response. If core numbers (setup cost, own capital, monthly sales, monthly expenses) are missing, warmly ask for the missing ones. Otherwise give concrete structuring advice.",
  "hyperlocal_insights": {{
    "local_demand": "1-2 sentences specific to their district/state & business",
    "seasonal_risk": "1-2 sentences on local seasonal or price risk",
    "cost_saving_tip": "1 practical local cost/margin tip",
    "next_actions": ["3 short concrete next steps"]
  }}
}}"""

    ai_result = _call_gemini(prompt)
    if ai_result:
        _apply_extracted_fields(session, ai_result.get("extracted", {}))
        snapshot = build_structuring_snapshot(session)
        insights = ai_result.get("hyperlocal_insights") or _default_hyperlocal(session, snapshot)
        reply = (ai_result.get("reply") or "").strip() or _build_offline_reply(session, snapshot)
    else:
        extracted = _heuristic_extract(user_message, session)
        _apply_extracted_fields(session, extracted)
        snapshot = build_structuring_snapshot(session)
        insights = _default_hyperlocal(session, snapshot)
        reply = _build_offline_reply(session, snapshot)

    session.structuring_snapshot = snapshot
    existing_grounding = (session.hyperlocal_insights or {}).get("market_grounding")
    current_loc = ", ".join(p for p in [session.village, session.district, session.state] if p) or "Rural India"
    needs_grounding = (
        (snapshot.get("ready") or session.district or session.state)
        and (not existing_grounding or existing_grounding.get("location") != current_loc)
    )
    if needs_grounding:
        insights["market_grounding"] = fetch_hyperlocal_market_data(
            session.business_idea,
            session.sector,
            session.village,
            session.district,
            session.state,
        )
    elif existing_grounding:
        insights["market_grounding"] = existing_grounding
    session.hyperlocal_insights = insights
    session.save()

    return {
        "reply": reply,
        "snapshot": snapshot,
        "insights": insights,
    }
