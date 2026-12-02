import uuid
from django.conf import settings
from django.db import models


class AdvisorySession(models.Model):
    """Single conversational advisory & financial structuring session."""

    SECTOR_CHOICES = [
        ("dairy", "Dairy & Livestock"),
        ("grocery", "Kirana / Retail Shop"),
        ("agriculture", "Agriculture & Allied"),
        ("tailoring", "Tailoring & Apparel"),
        ("handicraft", "Handicrafts & Artisan"),
        ("poultry", "Poultry & Fishery"),
        ("food_processing", "Food & Agro Processing"),
        ("other", "Other Micro-Enterprise"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="advisory_sessions",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    title = models.CharField(max_length=160, default="New Business Plan")

    # Plain-English extracted business & location context
    business_idea = models.CharField(max_length=200, blank=True)
    sector = models.CharField(max_length=50, choices=SECTOR_CHOICES, blank=True)
    village = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)

    # Plain-English financial inputs (no jargon)
    own_capital = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    total_setup_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    expected_monthly_sales = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    monthly_operating_costs = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    loan_tenure_months = models.PositiveIntegerField(default=24)
    annual_interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=10.00)

    # Computed structuring & hyper-local AI insights
    structuring_snapshot = models.JSONField(default=dict)
    hyperlocal_insights = models.JSONField(default=dict)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title


class ChatMessage(models.Model):
    """Stores conversational turns between the entrepreneur and the AI advisor."""

    ROLE_CHOICES = [
        ("user", "User"),
        ("assistant", "Assistant"),
    ]

    session = models.ForeignKey(
        AdvisorySession,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.content[:50]}"
