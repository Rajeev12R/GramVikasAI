from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from businesses.models import BusinessProfile
from finance.models import FinancialPlan
from advisory.models import AdvisoryReport
from finance.calculators import calculate_monthly_profit
from .decorators import staff_required
from .forms import PerformanceForm, SchemeForm, ApplicationReviewForm
from .models import (AuditLog, BusinessPerformance, FeasibilityApplication, GovernmentScheme, UserNotification)

def _log(actor, action, detail=""):
    AuditLog.objects.create(actor=actor, action=action, detail=detail)

def _notify(user, title, message, url=""):
    UserNotification.objects.create(recipient=user, title=title, message=message, url=url)

@staff_required
def admin_dashboard(request):
    context = {
        "users_count": __import__("django.contrib.auth", fromlist=["get_user_model"]).get_user_model().objects.count(),
        "business_count": BusinessProfile.objects.count(),
        "plan_count": FinancialPlan.objects.count(),
        "pending_count": FeasibilityApplication.objects.filter(status__in=["submitted", "review", "revision"]).count(),
        "applications": FeasibilityApplication.objects.select_related("applicant", "report__financial_plan__business")[:8],
        "sector_data": list(BusinessProfile.objects.values("business_type").annotate(total=Count("id")).order_by("-total")),
        "recent_logs": AuditLog.objects.select_related("actor")[:8],
        "schemes_count": GovernmentScheme.objects.filter(is_active=True).count(),
    }
    context["metrics"] = [
        ("Users", context["users_count"], "Registered entrepreneurs"),
        ("Businesses", context["business_count"], "Business profiles"),
        ("Simulations", context["plan_count"], "Financial plans"),
        ("Pending reviews", context["pending_count"], "Applications in queue"),
    ]
    return render(request, "operations/admin_dashboard.html", context)

@staff_required
def admin_users(request):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    q = request.GET.get("q", "").strip()
    users = User.objects.all().order_by("-date_joined")
    if q:
        users = users.filter(username__icontains=q) | users.filter(email__icontains=q)
    return render(request, "operations/admin_users.html", {"users": users[:200], "q": q})

@staff_required
def toggle_user_active(request, user_id):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    target = get_object_or_404(User, pk=user_id)
    if request.method == "POST":
        if target.pk == request.user.pk:
            messages.error(request, "You cannot deactivate your own account.")
        elif target.is_superuser:
            messages.error(request, "A superuser account cannot be changed here.")
        else:
            target.is_active = not target.is_active
            target.save(update_fields=["is_active"])
            action = "User activated" if target.is_active else "User deactivated"
            _log(request.user, action, target.username)
            messages.success(request, f"{target.username} has been {'activated' if target.is_active else 'deactivated'}.")
    return redirect("admin_users")


@staff_required
def admin_businesses(request):
    businesses = BusinessProfile.objects.select_related("owner").order_by("-created_at")
    return render(request, "operations/admin_businesses.html", {"businesses": businesses})

@login_required
def submit_application(request, report_id):
    report = get_object_or_404(AdvisoryReport.objects.select_related("financial_plan__business"), pk=report_id, financial_plan__business__owner=request.user)
    if request.method == "POST":
        app, created = FeasibilityApplication.objects.get_or_create(report=report, defaults={"applicant": request.user})
        if not created and app.status in ["revision", "rejected"]:
            app.status = "submitted"; app.review_note = ""; app.save(update_fields=["status", "review_note", "updated_at"])
        _log(request.user, "Application submitted", f"Report #{report.pk}")
        messages.success(request, "Your feasibility report has been submitted for review.")
        return redirect("my_applications")
    return redirect("financial_plan_detail", plan_id=report.financial_plan_id)

@login_required
def my_applications(request):
    apps = FeasibilityApplication.objects.filter(applicant=request.user).select_related("report__financial_plan__business")
    return render(request, "operations/my_applications.html", {"applications": apps})

@staff_required
def admin_applications(request):
    status = request.GET.get("status", "")
    apps = FeasibilityApplication.objects.select_related("applicant", "reviewer", "report__financial_plan__business")
    if status:
        apps = apps.filter(status=status)
    return render(request, "operations/admin_applications.html", {"applications": apps, "status": status, "statuses": FeasibilityApplication.STATUS_CHOICES})

@staff_required
def review_application(request, application_id):
    app = get_object_or_404(FeasibilityApplication.objects.select_related("applicant", "report__financial_plan__business"), pk=application_id)
    if request.method == "POST":
        form = ApplicationReviewForm(request.POST, instance=app)
        if form.is_valid():
            reviewed = form.save(commit=False); reviewed.reviewer = request.user; reviewed.save()
            _notify(app.applicant, "Feasibility report updated", f"Your report for {app.report.financial_plan.business.business_name} is now: {reviewed.get_status_display()}. {reviewed.review_note}", "/operations/applications/")
            _log(request.user, "Application reviewed", f"Application #{app.pk}: {reviewed.status}")
            messages.success(request, "Review decision saved and entrepreneur notified.")
            return redirect("admin_applications")
    else:
        form = ApplicationReviewForm(instance=app)
    return render(request, "operations/review_application.html", {"application": app, "form": form})

@login_required
def performance_tracker(request, business_id):
    business = get_object_or_404(BusinessProfile, pk=business_id, owner=request.user)
    if request.method == "POST":
        form = PerformanceForm(request.POST)
        if form.is_valid():
            entry = form.save(commit=False); entry.business = business
            try:
                entry.save()
                messages.success(request, "Monthly performance saved.")
                return redirect("performance_tracker", business_id=business.pk)
            except Exception:
                form.add_error("month", "An entry for this business and month already exists.")
    else:
        form = PerformanceForm()
    entries = business.performance_entries.all()
    plans = business.financial_plans.order_by("-created_at")
    latest_entry = entries.first()
    latest_plan = plans.first()
    revenue_variance = None
    if latest_entry and latest_plan and latest_plan.monthly_revenue:
        revenue_variance = (latest_entry.actual_revenue - latest_plan.monthly_revenue) / latest_plan.monthly_revenue * Decimal("100")
    return render(request, "operations/performance_tracker.html", {"business": business, "form": form, "entries": entries, "plans": plans, "latest_entry": latest_entry, "latest_plan": latest_plan, "revenue_variance": revenue_variance})

@login_required
def what_if_simulator(request, plan_id):
    plan = get_object_or_404(FinancialPlan.objects.select_related("business"), pk=plan_id, business__owner=request.user)
    result = None
    if request.method == "POST":
        try:
            revenue_change = Decimal(request.POST.get("revenue_change", "0")) / Decimal("100")
            cost_change = Decimal(request.POST.get("cost_change", "0")) / Decimal("100")
            if not Decimal("-90") <= revenue_change * 100 <= Decimal("500") or not Decimal("-90") <= cost_change * 100 <= Decimal("500"):
                raise InvalidOperation
            revenue = plan.monthly_revenue * (1 + revenue_change)
            fixed = plan.monthly_fixed_costs * (1 + cost_change)
            variable = revenue * plan.variable_cost_ratio
            profit = calculate_monthly_profit(revenue, fixed + variable)
            baseline = calculate_monthly_profit(plan.monthly_revenue, plan.monthly_fixed_costs + plan.monthly_revenue * plan.variable_cost_ratio)
            result = {"revenue": revenue, "expenses": fixed + variable, "profit": profit, "baseline": baseline, "delta": profit - baseline}
        except (InvalidOperation, ValueError):
            messages.error(request, "Enter valid percentage changes between -90% and 500%.")
    return render(request, "operations/what_if.html", {"plan": plan, "result": result})

@login_required
def scheme_directory(request):
    schemes = GovernmentScheme.objects.filter(is_active=True)
    q = request.GET.get("q", "").strip()
    if q:
        from django.db.models import Q
        schemes = schemes.filter(Q(name__icontains=q) | Q(sectors__icontains=q) | Q(short_description__icontains=q))
    return render(request, "operations/scheme_directory.html", {"schemes": schemes, "q": q})

@staff_required
def admin_schemes(request):
    return render(request, "operations/admin_schemes.html", {"schemes": GovernmentScheme.objects.all()})

@staff_required
def scheme_create(request):
    form = SchemeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        scheme = form.save(); _log(request.user, "Government scheme created", scheme.name)
        messages.success(request, "Scheme added."); return redirect("admin_schemes")
    return render(request, "operations/scheme_form.html", {"form": form, "heading": "Add government scheme"})

@staff_required
def scheme_edit(request, scheme_id):
    scheme = get_object_or_404(GovernmentScheme, pk=scheme_id)
    form = SchemeForm(request.POST or None, instance=scheme)
    if request.method == "POST" and form.is_valid():
        form.save(); _log(request.user, "Government scheme updated", scheme.name)
        messages.success(request, "Scheme updated."); return redirect("admin_schemes")
    return render(request, "operations/scheme_form.html", {"form": form, "heading": "Edit government scheme"})

@login_required
def notifications(request):
    items = request.user.gramvikas_notifications.all()
    if request.method == "POST":
        items.filter(is_read=False).update(is_read=True)
        return redirect("notifications")
    return render(request, "operations/notifications.html", {"notifications": items})
