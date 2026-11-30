from django.conf import settings
from django.db import models
from django.utils import timezone
from finance.models import FinancialPlan
from businesses.models import BusinessProfile


class GovernmentScheme(models.Model):
    name = models.CharField(max_length=220)
    ministry = models.CharField(max_length=220, blank=True)
    description = models.TextField(blank=True)
    applicable_sectors = models.JSONField(default=list, blank=True)
    eligibility = models.JSONField(default=list, blank=True)
    benefits = models.TextField(blank=True)
    required_documents = models.JSONField(default=list, blank=True)
    official_url = models.URLField(blank=True)
    max_project_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    last_verified = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Application(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Submitted'
        REVIEW = 'review', 'Under review'
        REVISION = 'revision', 'Needs revision'
        APPROVED = 'approved', 'Reviewed – approved'
        REJECTED = 'rejected', 'Reviewed – not approved'

    financial_plan = models.OneToOneField(FinancialPlan, on_delete=models.CASCADE, related_name='application')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='applications')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_applications')
    submitted_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f'{self.financial_plan.business.business_name} – {self.get_status_display()}'


class Review(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='reviews')
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='application_reviews')
    decision = models.CharField(max_length=20, choices=Application.Status.choices)
    comments = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class BusinessPerformance(models.Model):
    business = models.ForeignKey(BusinessProfile, on_delete=models.CASCADE, related_name='performance_records')
    month = models.DateField(help_text='Use the first day of the reporting month.')
    actual_revenue = models.DecimalField(max_digits=14, decimal_places=2)
    actual_expenses = models.DecimalField(max_digits=14, decimal_places=2)
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-month']
        constraints = [models.UniqueConstraint(fields=['business', 'month'], name='unique_business_performance_month')]

    @property
    def actual_profit(self):
        return self.actual_revenue - self.actual_expenses

    def __str__(self):
        return f'{self.business.business_name} – {self.month:%b %Y}'


class Notification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='platform_notifications')
    title = models.CharField(max_length=180)
    message = models.TextField()
    url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=120)
    object_type = models.CharField(max_length=120, blank=True)
    object_id = models.CharField(max_length=80, blank=True)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
