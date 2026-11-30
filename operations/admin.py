from django.contrib import admin
from .models import AuditLog, BusinessPerformance, FeasibilityApplication, GovernmentScheme, UserNotification
@admin.register(FeasibilityApplication)
class ApplicationAdmin(admin.ModelAdmin):
 list_display = ("id", "applicant", "status", "reviewer", "submitted_at")
 list_filter = ("status", "submitted_at")
 search_fields = ("applicant__username", "report__financial_plan__business__business_name")
@admin.register(BusinessPerformance)
class PerformanceAdmin(admin.ModelAdmin):
 list_display = ("business", "month", "actual_revenue", "actual_expenses")
 list_filter = ("month",)
@admin.register(GovernmentScheme)
class SchemeAdmin(admin.ModelAdmin):
 list_display = ("name", "is_active", "last_verified")
 list_filter = ("is_active",)
 search_fields = ("name", "sectors")
admin.site.register([AuditLog, UserNotification])
