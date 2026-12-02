from django.contrib import admin
from .models import AdvisorySession, ChatMessage


@admin.register(AdvisorySession)
class AdvisorySessionAdmin(admin.ModelAdmin):
    list_display = ("title", "business_idea", "district", "state", "own_capital", "total_setup_cost", "updated_at")
    list_filter = ("sector", "state")
    search_fields = ("title", "business_idea", "village", "district", "state")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("session", "role", "created_at")
    list_filter = ("role",)
