from django.contrib import admin
from .models import Application, Review, BusinessPerformance, GovernmentScheme, Notification, AuditLog

@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('id', 'financial_plan', 'submitted_by', 'status', 'reviewer', 'submitted_at')
    list_filter = ('status', 'submitted_at')
    search_fields = ('financial_plan__business__business_name', 'submitted_by__username')

@admin.register(GovernmentScheme)
class GovernmentSchemeAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'last_verified', 'updated_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'ministry')

admin.site.register(Review)
admin.site.register(BusinessPerformance)
admin.site.register(Notification)
admin.site.register(AuditLog)
