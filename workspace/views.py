import json
from decimal import Decimal, InvalidOperation
from functools import wraps
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from businesses.models import BusinessProfile
from finance.models import FinancialPlan
from finance.calculators import calculate_monthly_profit, calculate_break_even_sales, calculate_loan_emi
from advisory.models import AdvisoryReport
from .models import Application, Review, BusinessPerformance, GovernmentScheme, Notification, AuditLog
from .forms import PerformanceForm, ReviewForm, SchemeForm


def _audit(user, action, obj=None, details=''):
    AuditLog.objects.create(actor=user, action=action, object_type=obj.__class__.__name__ if obj else '', object_id=str(obj.pk) if obj else '', details=details)

@login_required
def notifications(request):
    items = Notification.objects.filter(recipient=request.user)
    if request.method == 'POST':
        items.filter(is_read=False).update(is_read=True)
        return redirect('workspace:notifications')
    return render(request, 'workspace/notifications.html', {'notifications': items[:100]})

@login_required
def submit_application(request, plan_id):
    plan = get_object_or_404(FinancialPlan.objects.select_related('business'), pk=plan_id, business__owner=request.user)
    if not hasattr(plan, 'advisory_report'):
        messages.error(request, 'Generate the feasibility report before submitting it for review.')
        return redirect('financial_plan_detail', plan_id=plan.pk)
    application, created = Application.objects.get_or_create(financial_plan=plan, defaults={'submitted_by': request.user})
    if not created and application.status not in (Application.Status.REVISION,):
        messages.info(request, 'This report has already been submitted. You can track its review status below.')
    else:
        application.status = Application.Status.SUBMITTED
        application.submitted_by = request.user
        application.reviewer = None
        application.save()
        Notification.objects.create(recipient=request.user, title='Report submitted', message=f'{plan.business.business_name}: your feasibility report is now in the review queue.', url='/workspace/applications/')
        for admin_user in __import__('django.contrib.auth', fromlist=['get_user_model']).get_user_model().objects.filter(is_staff=True, is_active=True):
            Notification.objects.create(recipient=admin_user, title='New report for review', message=f'{request.user.username} submitted {plan.business.business_name}.', url='/workspace/review/')
        _audit(request.user, 'application_submitted', application)
        messages.success(request, 'Your feasibility report has been submitted for review.')
    return redirect('workspace:my_applications')

@login_required
def my_applications(request):
    apps = Application.objects.filter(submitted_by=request.user).select_related('financial_plan__business', 'reviewer').prefetch_related('reviews')
    return render(request, 'workspace/my_applications.html', {'applications': apps})

@staff_member_required(login_url='/accounts/login/')
def admin_dashboard(request):
    apps = Application.objects.select_related('financial_plan__business', 'submitted_by').all()
    businesses = BusinessProfile.objects.select_related('owner')
    plans = FinancialPlan.objects.select_related('business')
    sector_rows = list(businesses.values('business_type').annotate(total=Count('id')).order_by('-total'))
    district_rows = list(businesses.values('district').annotate(total=Count('id')).order_by('-total')[:8])
    context = {
        'user_count': __import__('django.contrib.auth', fromlist=['get_user_model']).get_user_model().objects.filter(is_active=True, is_staff=False).count(),
        'business_count': businesses.count(), 'simulation_count': plans.count(),
        'pending_count': apps.filter(status__in=[Application.Status.SUBMITTED, Application.Status.REVIEW]).count(),
        'approved_count': apps.filter(status=Application.Status.APPROVED).count(),
        'application_count': apps.count(), 'latest_applications': apps[:8],
        'sector_labels': json.dumps([dict(BusinessProfile.BUSINESS_TYPES).get(x['business_type'], x['business_type']) for x in sector_rows]),
        'sector_values': json.dumps([x['total'] for x in sector_rows]),
        'district_labels': json.dumps([x['district'] or 'Not specified' for x in district_rows]),
        'district_values': json.dumps([x['total'] for x in district_rows]),
        'active_schemes': GovernmentScheme.objects.filter(is_active=True).count(),
        'recent_logs': AuditLog.objects.select_related('actor')[:8],
    }
    return render(request, 'workspace/admin_dashboard.html', context)

@staff_member_required(login_url='/accounts/login/')
def admin_users(request):
    from django.contrib.auth import get_user_model
    User = get_user_model()
    qs = User.objects.annotate(business_count=Count('business_profiles')).order_by('-date_joined')
    query = request.GET.get('q', '').strip()
    if query:
        qs = qs.filter(username__icontains=query) | qs.filter(email__icontains=query)
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return render(request, 'workspace/admin_users.html', {'page': page, 'query': query})

@staff_member_required(login_url='/accounts/login/')
def admin_businesses(request):
    qs = BusinessProfile.objects.select_related('owner').order_by('-created_at')
    query = request.GET.get('q', '').strip()
    if query:
        qs = qs.filter(business_name__icontains=query) | qs.filter(district__icontains=query) | qs.filter(owner__username__icontains=query)
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return render(request, 'workspace/admin_businesses.html', {'page': page, 'query': query})

@staff_member_required(login_url='/accounts/login/')
def review_queue(request):
    qs = Application.objects.select_related('financial_plan__business', 'submitted_by', 'reviewer').exclude(status__in=[Application.Status.APPROVED, Application.Status.REJECTED])
    return render(request, 'workspace/review_queue.html', {'applications': qs})

@staff_member_required(login_url='/accounts/login/')
def review_application(request, application_id):
    application = get_object_or_404(Application.objects.select_related('financial_plan__business', 'submitted_by'), pk=application_id)
    if request.method == 'POST':
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save(commit=False)
            review.application = application
            review.reviewer = request.user
            review.save()
            application.status = review.decision
            application.reviewer = request.user
            application.save(update_fields=['status', 'reviewer', 'updated_at'])
            label = application.get_status_display()
            Notification.objects.create(recipient=application.submitted_by, title='Feasibility report updated', message=f'{application.financial_plan.business.business_name}: {label}. {review.comments}', url='/workspace/my-applications/')
            _audit(request.user, 'application_reviewed', application, review.comments)
            messages.success(request, 'Review decision saved and entrepreneur notified.')
            return redirect('workspace:review_queue')
    else:
        form = ReviewForm(initial={'decision': Application.Status.REVIEW})
    report = getattr(application.financial_plan, 'advisory_report', None)
    return render(request, 'workspace/review_application.html', {'application': application, 'form': form, 'report': report})

@login_required
def performance_list(request, business_id):
    business = get_object_or_404(BusinessProfile, pk=business_id, owner=request.user)
    records = business.performance_records.all()
    if request.method == 'POST':
        form = PerformanceForm(request.POST)
        if form.is_valid():
            record = form.save(commit=False)
            record.business = business
            try:
                record.save()
            except Exception:
                form.add_error('month', 'A record for this business and month already exists.')
            else:
                _audit(request.user, 'performance_record_added', record)
                messages.success(request, 'Monthly performance saved.')
                return redirect('workspace:performance', business_id=business.pk)
    else:
        form = PerformanceForm(initial={'month': timezone.localdate().replace(day=1)})
    projected = business.financial_plans.order_by('-created_at').first()
    return render(request, 'workspace/performance.html', {'business': business, 'records': records, 'form': form, 'projected': projected})

@login_required
def what_if(request, plan_id):
    plan = get_object_or_404(FinancialPlan.objects.select_related('business'), pk=plan_id, business__owner=request.user)
    inputs = {'revenue_change': 0, 'expense_change': 0, 'loan_amount': str(plan.loan_amount)}
    result = None
    if request.method == 'POST':
        try:
            revenue_change = Decimal(request.POST.get('revenue_change', '0'))
            expense_change = Decimal(request.POST.get('expense_change', '0'))
            loan_amount = Decimal(request.POST.get('loan_amount', str(plan.loan_amount)))
            if not Decimal('-90') <= revenue_change <= Decimal('300') or not Decimal('-90') <= expense_change <= Decimal('300') or loan_amount < 0:
                raise InvalidOperation
            revenue = plan.monthly_revenue * (1 + revenue_change / 100)
            fixed = plan.monthly_fixed_costs * (1 + expense_change / 100)
            variable = revenue * plan.variable_cost_ratio
            profit = calculate_monthly_profit(revenue, fixed + variable)
            emi = calculate_loan_emi(loan_amount, plan.annual_interest_rate, plan.loan_tenure_months) if loan_amount and plan.annual_interest_rate else Decimal('0')
            break_even = calculate_break_even_sales(fixed, plan.variable_cost_ratio)
            result = {'revenue': revenue, 'expenses': fixed + variable, 'profit': profit, 'emi': emi, 'break_even': break_even, 'cash_after_emi': profit - emi}
            inputs = {'revenue_change': revenue_change, 'expense_change': expense_change, 'loan_amount': loan_amount}
        except (InvalidOperation, ValueError, TypeError):
            messages.error(request, 'Enter valid scenario values. Revenue and expense changes must be between -90% and 300%; loan cannot be negative.')
    return render(request, 'workspace/what_if.html', {'plan': plan, 'inputs': inputs, 'result': result})

@staff_member_required(login_url='/accounts/login/')
def scheme_list(request):
    schemes = GovernmentScheme.objects.all()
    return render(request, 'workspace/schemes.html', {'schemes': schemes})

@staff_member_required(login_url='/accounts/login/')
def scheme_create(request):
    if request.method == 'POST':
        form = SchemeForm(request.POST)
        if form.is_valid():
            scheme = form.save()
            _audit(request.user, 'scheme_created', scheme)
            messages.success(request, 'Government scheme created.')
            return redirect('workspace:schemes')
    else:
        form = SchemeForm()
    return render(request, 'workspace/scheme_form.html', {'form': form, 'heading': 'Add government scheme'})

@staff_member_required(login_url='/accounts/login/')
def scheme_edit(request, scheme_id):
    scheme = get_object_or_404(GovernmentScheme, pk=scheme_id)
    if request.method == 'POST':
        form = SchemeForm(request.POST, instance=scheme)
        if form.is_valid():
            form.save()
            _audit(request.user, 'scheme_updated', scheme)
            messages.success(request, 'Scheme updated.')
            return redirect('workspace:schemes')
    else:
        form = SchemeForm(instance=scheme)
    return render(request, 'workspace/scheme_form.html', {'form': form, 'heading': 'Edit government scheme'})
