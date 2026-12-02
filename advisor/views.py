import json
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .ai_engine import VALID_SECTORS, _default_hyperlocal, process_chat_turn
from .market_grounding import fetch_hyperlocal_market_data
from .models import AdvisorySession, ChatMessage
from .structuring import build_structuring_snapshot


def staff_required(view_func):
    return user_passes_test(
        lambda u: u.is_authenticated and u.is_staff,
        login_url="login",
    )(view_func)

WELCOME_MESSAGE = (
    "Namaste! Tell me about the rural business you want to start or grow — "
    "what the business is, your village/district, how much money you have, "
    "and what you expect to earn and spend each month.\n\n"
    "For example: *\"I want to start a 2-buffalo dairy in Nabha, Patiala, Punjab. "
    "I have ₹40,000, setup needs ₹1.2 lakh, expecting ₹35,000 monthly sales and ₹14,000 monthly expenses.\"*"
)


def _ensure_session_key(request) -> str:
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _owned_sessions_qs(request):
    skey = _ensure_session_key(request)
    if request.user.is_authenticated:
        # Claim any anonymous sessions from this browser session
        AdvisorySession.objects.filter(user__isnull=True, session_key=skey).update(user=request.user)
        return AdvisorySession.objects.filter(Q(user=request.user) | Q(session_key=skey))
    return AdvisorySession.objects.filter(user__isnull=True, session_key=skey)


def _find_empty_session(qs):
    return (
        qs.filter(
            business_idea="",
            own_capital__isnull=True,
            total_setup_cost__isnull=True,
            expected_monthly_sales__isnull=True,
            monthly_operating_costs__isnull=True,
        )
        .exclude(messages__role="user")
        .first()
    )


def _create_fresh_session(request) -> AdvisorySession:
    skey = _ensure_session_key(request)
    session = AdvisorySession.objects.create(
        user=request.user if request.user.is_authenticated else None,
        session_key=skey,
    )
    ChatMessage.objects.create(
        session=session,
        role="assistant",
        content=WELCOME_MESSAGE,
    )
    return session


def _serialize_fields(session: AdvisorySession) -> dict:
    return {
        "title": session.title,
        "business_idea": session.business_idea,
        "sector": session.sector,
        "village": session.village,
        "district": session.district,
        "state": session.state,
        "own_capital": int(session.own_capital) if session.own_capital is not None else "",
        "total_setup_cost": int(session.total_setup_cost) if session.total_setup_cost is not None else "",
        "expected_monthly_sales": int(session.expected_monthly_sales) if session.expected_monthly_sales is not None else "",
        "monthly_operating_costs": int(session.monthly_operating_costs) if session.monthly_operating_costs is not None else "",
        "loan_tenure_months": session.loan_tenure_months,
        "annual_interest_rate": float(session.annual_interest_rate),
    }


def home(request):
    return render(request, "advisor/home.html")


def workbench(request, session_id=None):
    qs = _owned_sessions_qs(request)
    if session_id is not None:
        session = get_object_or_404(qs, pk=session_id)
    else:
        session = qs.first() or _create_fresh_session(request)

    if not session.structuring_snapshot:
        session.structuring_snapshot = build_structuring_snapshot(session)
    if not session.hyperlocal_insights:
        session.hyperlocal_insights = _default_hyperlocal(session, session.structuring_snapshot)

    populated_qs = qs.filter(
        Q(business_idea__gt="")
        | Q(own_capital__isnull=False)
        | Q(total_setup_cost__isnull=False)
        | Q(messages__role="user")
    ).distinct()
    recent_sessions = list(populated_qs[:8])
    if all(s.id != session.id for s in recent_sessions):
        recent_sessions.insert(0, session)
    messages_list = session.messages.all()

    return render(
        request,
        "advisor/workbench.html",
        {
            "active_session": session,
            "recent_sessions": recent_sessions,
            "chat_messages": messages_list,
            "fields_data": _serialize_fields(session),
            "snapshot_data": session.structuring_snapshot,
            "insights_data": session.hyperlocal_insights,
            "sector_choices": AdvisorySession.SECTOR_CHOICES,
        },
    )


def new_session(request):
    qs = _owned_sessions_qs(request)
    session = _find_empty_session(qs) or _create_fresh_session(request)
    return redirect("advisor:session_detail", session_id=session.id)


@require_POST
def chat_api(request, session_id):
    session = get_object_or_404(_owned_sessions_qs(request), pk=session_id)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    user_message = (payload.get("message") or "").strip()
    if not user_message:
        return JsonResponse({"error": "Message cannot be empty"}, status=400)

    ChatMessage.objects.create(session=session, role="user", content=user_message)
    result = process_chat_turn(session, user_message)
    ChatMessage.objects.create(session=session, role="assistant", content=result["reply"])

    return JsonResponse({
        "reply": result["reply"],
        "fields": _serialize_fields(session),
        "snapshot": result["snapshot"],
        "insights": result["insights"],
    })


@require_POST
def update_workbench_api(request, session_id):
    session = get_object_or_404(_owned_sessions_qs(request), pk=session_id)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    for str_field in ("business_idea", "village", "district", "state"):
        if str_field in payload:
            setattr(session, str_field, str(payload[str_field] or "").strip()[:180])

    if "sector" in payload:
        sec = str(payload["sector"] or "").strip().lower()
        if sec in VALID_SECTORS or sec == "":
            session.sector = sec

    for dec_field in (
        "own_capital",
        "total_setup_cost",
        "expected_monthly_sales",
        "monthly_operating_costs",
        "annual_interest_rate",
    ):
        if dec_field in payload:
            raw = payload[dec_field]
            if raw in (None, ""):
                if dec_field != "annual_interest_rate":
                    setattr(session, dec_field, None)
            else:
                try:
                    val = Decimal(str(raw))
                    if val >= 0:
                        setattr(session, dec_field, val)
                except (InvalidOperation, ValueError):
                    pass

    if "loan_tenure_months" in payload:
        try:
            t = int(payload["loan_tenure_months"])
            if 3 <= t <= 120:
                session.loan_tenure_months = t
        except (TypeError, ValueError):
            pass

    if session.business_idea:
        loc = session.district or session.village or session.state
        session.title = f"{session.business_idea}" + (f" · {loc}" if loc else "")

    snapshot = build_structuring_snapshot(session)
    existing_grounding = (session.hyperlocal_insights or {}).get("market_grounding")
    insights = _default_hyperlocal(session, snapshot)
    if snapshot.get("ready") or session.district or session.state:
        insights["market_grounding"] = existing_grounding or fetch_hyperlocal_market_data(
            session.business_idea,
            session.sector,
            session.village,
            session.district,
            session.state,
        )
    session.structuring_snapshot = snapshot
    session.hyperlocal_insights = insights
    session.save()

    return JsonResponse({
        "fields": _serialize_fields(session),
        "snapshot": snapshot,
        "insights": insights,
    })


def session_dossier(request, session_id):
    session = get_object_or_404(_owned_sessions_qs(request), pk=session_id)
    snapshot = session.structuring_snapshot or build_structuring_snapshot(session)
    insights = session.hyperlocal_insights or _default_hyperlocal(session, snapshot)
    if (snapshot.get("ready") or session.district or session.state) and not insights.get("market_grounding"):
        insights["market_grounding"] = fetch_hyperlocal_market_data(
            session.business_idea,
            session.sector,
            session.village,
            session.district,
            session.state,
        )
    return render(
        request,
        "advisor/dossier.html",
        {
            "active_session": session,
            "snapshot": snapshot,
            "insights": insights,
        },
    )


@staff_required
def admin_portal(request):
    User = get_user_model()
    q = request.GET.get("q", "").strip()
    sector = request.GET.get("sector", "").strip()

    non_empty_filter = (
        Q(business_idea__gt="")
        | Q(own_capital__isnull=False)
        | Q(total_setup_cost__isnull=False)
        | Q(messages__role="user")
    )
    all_sessions = AdvisorySession.objects.filter(non_empty_filter).distinct()
    sessions_qs = all_sessions.select_related("user")
    if q:
        sessions_qs = sessions_qs.filter(
            Q(title__icontains=q)
            | Q(business_idea__icontains=q)
            | Q(district__icontains=q)
            | Q(state__icontains=q)
            | Q(user__username__icontains=q)
        )
    if sector:
        sessions_qs = sessions_qs.filter(sector=sector)

    total_sessions = all_sessions.count()
    ready_sessions = sum(1 for s in all_sessions if (s.structuring_snapshot or {}).get("ready"))
    sector_stats = list(
        all_sessions.exclude(sector="")
        .values("sector")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    users = User.objects.all().order_by("-date_joined")[:50]

    return render(
        request,
        "advisor/admin_portal.html",
        {
            "sessions": sessions_qs[:60],
            "users": users,
            "total_sessions": total_sessions,
            "ready_sessions": ready_sessions,
            "users_count": User.objects.count(),
            "sector_stats": sector_stats,
            "sector_choices": AdvisorySession.SECTOR_CHOICES,
            "q": q,
            "selected_sector": sector,
        },
    )


@staff_required
def admin_session_detail(request, session_id):
    session = get_object_or_404(AdvisorySession.objects.select_related("user"), pk=session_id)
    snapshot = session.structuring_snapshot or build_structuring_snapshot(session)
    insights = session.hyperlocal_insights or _default_hyperlocal(session, snapshot)

    return render(
        request,
        "advisor/admin_session_detail.html",
        {
            "target_session": session,
            "snapshot": snapshot,
            "insights": insights,
        },
    )


@staff_required
@require_POST
def admin_toggle_user(request, user_id):
    User = get_user_model()
    target = get_object_or_404(User, pk=user_id)
    if target.pk != request.user.pk and not target.is_superuser:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
    return redirect("advisor:admin_portal")
