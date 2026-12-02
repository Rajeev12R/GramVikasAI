"""Deterministic financial structuring & capital-gap scheme matching."""

from decimal import Decimal, ROUND_HALF_UP
from typing import Any


def _q2(val: Decimal) -> float:
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _q0(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_emi(principal: Decimal, annual_rate: Decimal, tenure_months: int) -> Decimal:
    """Standard reducing-balance monthly EMI."""
    if principal <= 0 or tenure_months <= 0:
        return Decimal("0")
    if annual_rate <= 0:
        return principal / Decimal(tenure_months)
    r = (annual_rate / Decimal("100")) / Decimal("12")
    factor = (Decimal("1") + r) ** tenure_months
    return (principal * r * factor) / (factor - Decimal("1"))


def max_affordable_loan(safe_emi: Decimal, annual_rate: Decimal, tenure_months: int) -> Decimal:
    """Invert the EMI formula to find the maximum loan a safe EMI can service."""
    if safe_emi <= 0 or tenure_months <= 0:
        return Decimal("0")
    if annual_rate <= 0:
        return safe_emi * Decimal(tenure_months)
    r = (annual_rate / Decimal("100")) / Decimal("12")
    factor = (Decimal("1") + r) ** tenure_months
    return safe_emi * (factor - Decimal("1")) / (r * factor)


def _match_gap_schemes(sector: str, capital_gap: Decimal, total_setup_cost: Decimal, state: str) -> list[dict[str, str]]:
    """Return ONLY schemes that directly address the user's capital gap and sector."""
    if total_setup_cost <= 0:
        return []

    schemes: list[dict[str, str]] = []
    gap_int = _q0(capital_gap)
    setup_int = _q0(total_setup_cost)

    if capital_gap <= 0:
        schemes.append({
            "name": "Self-Funded + Working Capital Buffer (PMMY Mudra Shishu)",
            "fit": "Your own capital already covers setup cost. Keep a ₹10,000–₹25,000 Mudra Shishu standby line only for seasonal stock.",
            "impact": "Zero mandatory EMI; keeps 100% of monthly profit.",
        })
        return schemes

    # MUDRA tiers based on exact gap
    if capital_gap <= Decimal("50000"):
        schemes.append({
            "name": "PMMY Mudra — Shishu (up to ₹50,000)",
            "fit": f"Covers your exact ₹{gap_int:,} funding gap with no collateral required.",
            "impact": "Collateral-free micro-loan (~9.5%–11.5% p.a.) from any regional rural or cooperative bank.",
        })
    elif capital_gap <= Decimal("500000"):
        schemes.append({
            "name": "PMMY Mudra — Kishore (₹50,001 to ₹5,00,000)",
            "fit": f"Sized for your ₹{gap_int:,} capital gap without needing land/property collateral.",
            "impact": "Structured 24–36 month repayment keeps monthly EMI manageable.",
        })

    # PMEGP for manufacturing / processing / dairy / tailoring / handicraft
    if sector in ("dairy", "tailoring", "handicraft", "food_processing", "poultry", "other") and total_setup_cost >= Decimal("50000"):
        subsidy_est = _q0(total_setup_cost * Decimal("0.25"))
        schemes.append({
            "name": "PMEGP (Rural 25%–35% Margin Money Subsidy)",
            "fit": f"For a ₹{setup_int:,} rural unit, PMEGP can subsidize ~₹{subsidy_est:,}–₹{_q0(total_setup_cost * Decimal('0.35')):,} of project cost.",
            "impact": "Reduces effective loan principal by 25%–35% after lock-in, directly lowering EMI.",
        })

    # Sector-specific gap fillers
    if sector == "food_processing":
        schemes.append({
            "name": "PMFME (PM Formalisation of Micro Food Processing)",
            "fit": f"35% credit-linked capital subsidy (up to ₹10 lakh) for your ₹{setup_int:,} food/agro unit.",
            "impact": "Cuts net borrowing by roughly one-third.",
        })
    elif sector in ("dairy", "poultry"):
        schemes.append({
            "name": "NLM / Dairy Entrepreneurship Subsidy & KCC Animal Husbandry",
            "fit": f"Working-capital KCC at ~7% effective interest (with prompt-repayment subvention) for feed & livestock.",
            "impact": "Saves 3%–4% annual interest compared to regular unsecured loans.",
        })
    elif sector == "agriculture":
        schemes.append({
            "name": "Kisan Credit Card (KCC) / Agri-Infrastructure Fund",
            "fit": "3% interest subvention on short-term crop/allied working capital.",
            "impact": "Keeps working-capital interest around ~4%–7% p.a.",
        })

    if state and state.strip().lower() == "punjab" and not schemes:
        schemes.append({
            "name": "Punjab State Rural Livelihood Mission (PSRLM) SHG Credit",
            "fit": f"Low-interest SHG/federation credit to bridge ₹{gap_int:,} locally.",
            "impact": "Lower interest than informal moneylenders.",
        })

    return schemes[:3]


def _bank_checklist(capital_gap: Decimal, sector: str) -> list[str]:
    """Return exact documents needed for the user's structured loan tier."""
    docs = [
        "Aadhaar Card & PAN Card (applicant)",
        "Passport-size photos (2) & active savings bank passbook (6-month statement)",
        "Gram Panchayat / local address & business location proof",
    ]
    if capital_gap > 0:
        docs.append("Equipment / livestock / stock quotation from local supplier")
    if capital_gap > Decimal("50000"):
        docs.append("1-page GramVikas Financial Structuring Dossier (this report)")
    if sector in ("dairy", "poultry", "agriculture"):
        docs.append("Land/shed ownership or lease agreement (for KCC / NLM)")
    elif sector == "food_processing":
        docs.append("Basic FSSAI registration receipt (₹100/yr at CSC)")
    return docs


def build_structuring_snapshot(session) -> dict[str, Any]:
    """Compute live financial structuring, safe EMI, 3 scenarios, and gap-matched schemes."""
    own = session.own_capital or Decimal("0")
    setup = session.total_setup_cost or Decimal("0")
    sales = session.expected_monthly_sales or Decimal("0")
    op_cost = session.monthly_operating_costs or Decimal("0")
    tenure = max(6, int(session.loan_tenure_months or 24))
    rate = session.annual_interest_rate if session.annual_interest_rate is not None else Decimal("10.0")

    has_core_numbers = setup > 0 and sales > 0
    if not has_core_numbers:
        return {
            "ready": False,
            "missing": _missing_fields(session),
        }

    op_profit = sales - op_cost
    margin_pct = (op_profit / sales * Decimal("100")) if sales > 0 else Decimal("0")
    capital_gap = max(Decimal("0"), setup - own)
    safe_emi_limit = max(Decimal("0"), op_profit * Decimal("0.40"))
    safe_loan_cap = max_affordable_loan(safe_emi_limit, rate, tenure)

    # Scenario 1: Bootstrap / Low-Risk (cap loan at 50% of safe_loan_cap or 0 if own >= setup)
    boot_loan = min(capital_gap, safe_loan_cap * Decimal("0.5")) if capital_gap > 0 else Decimal("0")
    boot_emi = calculate_emi(boot_loan, rate, tenure)
    boot_net = op_profit - boot_emi
    boot_scale_pct = min(100, _q0(((own + boot_loan) / setup) * Decimal("100"))) if setup > 0 else 100

    # Scenario 2: Recommended Balanced Structure (fit within safe_emi_limit)
    rec_loan = min(capital_gap, safe_loan_cap) if capital_gap > 0 else Decimal("0")
    rec_emi = calculate_emi(rec_loan, rate, tenure)
    rec_net = op_profit - rec_emi
    rec_shortfall = max(Decimal("0"), capital_gap - rec_loan)

    # Scenario 3: Full-Gap Loan Structure (borrow 100% of gap)
    full_loan = capital_gap
    full_emi = calculate_emi(full_loan, rate, tenure)
    full_net = op_profit - full_emi
    full_emi_ratio = (full_emi / op_profit * Decimal("100")) if op_profit > 0 else Decimal("100")

    # Verdict
    if op_profit <= 0:
        verdict = "Unit Economics Negative"
        verdict_tone = "danger"
        score = 22
        verdict_note = "Monthly operating costs exceed or equal expected sales. Fix pricing or cut costs before taking any loan."
    elif full_loan == 0:
        verdict = "Self-Funded & Healthy"
        verdict_tone = "good"
        score = 92
        verdict_note = "Your own capital covers the full setup cost with zero mandatory EMI pressure."
    elif full_emi <= safe_emi_limit:
        verdict = "Bankable & Safe"
        verdict_tone = "good"
        score = 84
        verdict_note = f"Full ₹{_q0(full_loan):,} loan EMI (₹{_q0(full_emi):,}/mo) stays within your safe 40% profit ceiling (₹{_q0(safe_emi_limit):,}/mo)."
    elif rec_loan > 0:
        verdict = "Needs Restructuring"
        verdict_tone = "warn"
        score = 62
        verdict_note = (
            f"Borrowing the full ₹{_q0(full_loan):,} creates an EMI of ₹{_q0(full_emi):,}/mo "
            f"({ _q0(full_emi_ratio) }% of operating profit). Cap loan at ₹{_q0(rec_loan):,} "
            f"and bridge the remaining ₹{_q0(rec_shortfall):,} via subsidy/phased rollout."
        )
    else:
        verdict = "High Debt Risk"
        verdict_tone = "danger"
        score = 35
        verdict_note = "Current profit margin cannot safely service a commercial loan. Start smaller or use subsidy-backed credit."

    payback_months = _q0(own / rec_net) if (own > 0 and rec_net > 0) else None

    return {
        "ready": True,
        "own_capital": _q0(own),
        "total_setup_cost": _q0(setup),
        "capital_gap": _q0(capital_gap),
        "expected_monthly_sales": _q0(sales),
        "monthly_operating_costs": _q0(op_cost),
        "monthly_operating_profit": _q0(op_profit),
        "margin_pct": _q2(margin_pct),
        "safe_emi_limit": _q0(safe_emi_limit),
        "safe_loan_cap": _q0(safe_loan_cap),
        "tenure_months": tenure,
        "interest_rate": _q2(rate),
        "payback_months": payback_months,
        "verdict": verdict,
        "verdict_tone": verdict_tone,
        "verdict_note": verdict_note,
        "readiness_score": score,
        "scenarios": [
            {
                "key": "bootstrap",
                "name": "Low-Risk Start",
                "badge": f"{boot_scale_pct}% initial scale",
                "loan": _q0(boot_loan),
                "emi": _q0(boot_emi),
                "net_monthly_income": _q0(boot_net),
                "note": "Keeps debt minimal so lean months never hurt cash flow.",
            },
            {
                "key": "recommended",
                "name": "Recommended Structure",
                "badge": "Best fit" if capital_gap > 0 else "Zero debt",
                "loan": _q0(rec_loan),
                "emi": _q0(rec_emi),
                "net_monthly_income": _q0(rec_net),
                "shortfall_to_bridge": _q0(rec_shortfall),
                "note": (
                    "Fits safely inside your 40% EMI ceiling."
                    if rec_shortfall == 0
                    else f"Pairs ₹{_q0(rec_loan):,} safe loan with ₹{_q0(rec_shortfall):,} subsidy/phased capex."
                ),
            },
            {
                "key": "full_loan",
                "name": "Full-Gap Loan",
                "badge": "Safe" if full_emi <= safe_emi_limit else "Over-leveraged",
                "loan": _q0(full_loan),
                "emi": _q0(full_emi),
                "net_monthly_income": _q0(full_net),
                "note": f"EMI takes {_q0(full_emi_ratio)}% of monthly operating profit.",
            },
        ],
        "matched_schemes": _match_gap_schemes(session.sector, capital_gap, setup, session.state),
        "bank_checklist": _bank_checklist(capital_gap, session.sector),
        "missing": _missing_fields(session),
    }


def _missing_fields(session) -> list[str]:
    missing = []
    if not session.business_idea:
        missing.append("business idea")
    if not (session.district or session.village or session.state):
        missing.append("village/district")
    if session.own_capital is None:
        missing.append("own capital")
    if session.total_setup_cost is None:
        missing.append("total setup cost")
    if session.expected_monthly_sales is None:
        missing.append("expected monthly sales")
    if session.monthly_operating_costs is None:
        missing.append("monthly operating costs")
    return missing
