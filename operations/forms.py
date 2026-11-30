from django import forms
from .models import BusinessPerformance, GovernmentScheme, FeasibilityApplication

class PerformanceForm(forms.ModelForm):
    class Meta:
        model = BusinessPerformance
        fields = ["month", "actual_revenue", "actual_expenses", "notes"]
        widgets = {"month": forms.DateInput(attrs={"type": "date"}), "actual_revenue": forms.NumberInput(attrs={"min": "0", "step": "0.01"}), "actual_expenses": forms.NumberInput(attrs={"min": "0", "step": "0.01"}), "notes": forms.TextInput(attrs={"placeholder": "Optional context"})}
    def clean(self):
        data = super().clean()
        for field in ("actual_revenue", "actual_expenses"):
            if data.get(field) is not None and data[field] < 0:
                self.add_error(field, "Amount cannot be negative.")
        return data

class SchemeForm(forms.ModelForm):
    class Meta:
        model = GovernmentScheme
        fields = ["name", "short_description", "sectors", "eligibility", "benefits", "required_documents", "official_url", "is_active", "last_verified"]
        widgets = {"last_verified": forms.DateInput(attrs={"type": "date"})}

class ApplicationReviewForm(forms.ModelForm):
    class Meta:
        model = FeasibilityApplication
        fields = ["status", "review_note"]
        widgets = {"review_note": forms.Textarea(attrs={"rows": 4, "placeholder": "Explain the decision or requested changes"})}
