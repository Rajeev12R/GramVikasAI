from django.conf import settings
from django.db import models
from businesses.models import BusinessProfile
from advisory.models import AdvisoryReport

class FeasibilityApplication(models.Model):
    STATUS_CHOICES = [
        ("submitted", "Submitted"), ("review", "Under review"),
        ("revision", "Needs revision"), ("approved", "Reviewed & approved"),
        ("rejected", "Not approved"),
    ]
    report = models.OneToOneField(AdvisoryReport, on_delete=models.CASCADE, related_name="application")
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feasibility_applications")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="submitted")
    review_note = models.TextField(blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_applications")
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-updated_at"]
    def __str__(self):
        return f"Application #{self.pk} - {self.report.financial_plan.business.business_name}"

class BusinessPerformance(models.Model):
    business = models.ForeignKey(BusinessProfile, on_delete=models.CASCADE, related_name="performance_entries")
    month = models.DateField(help_text="Use the first day of the month")
    actual_revenue = models.DecimalField(max_digits=12, decimal_places=2)
    actual_expenses = models.DecimalField(max_digits=12, decimal_places=2)
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-month"]
        constraints = [models.UniqueConstraint(fields=["business", "month"], name="unique_business_performance_month")]
    @property
    def actual_profit(self):
        return self.actual_revenue - self.actual_expenses
    def __str__(self):
        return f"{self.business.business_name} - {self.month:%b %Y}"

class GovernmentScheme(models.Model):
    name = models.CharField(max_length=180)
    short_description = models.TextField()
    sectors = models.CharField(max_length=250, blank=True, help_text="Comma-separated business sectors")
    eligibility = models.TextField(blank=True)
    benefits = models.TextField(blank=True)
    required_documents = models.TextField(blank=True)
    official_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    last_verified = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["name"]
    def __str__(self):
        return self.name

class UserNotification(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="gramvikas_notifications")
    title = models.CharField(max_length=180)
    message = models.TextField()
    url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at"]
    def __str__(self):
        return self.title

class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=180)
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at"]
    def __str__(self):
        return f"{self.action} ({self.created_at:%Y-%m-%d %H:%M})"
