from django import forms
from .models import BusinessPerformance, Review, GovernmentScheme, Application

BASE = 'w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-500/10'

class PerformanceForm(forms.ModelForm):
    class Meta:
        model = BusinessPerformance
        fields = ['month', 'actual_revenue', 'actual_expenses', 'notes']
        widgets = {
            'month': forms.DateInput(attrs={'type': 'date', 'class': BASE}),
            'actual_revenue': forms.NumberInput(attrs={'min': '0', 'step': '0.01', 'class': BASE}),
            'actual_expenses': forms.NumberInput(attrs={'min': '0', 'step': '0.01', 'class': BASE}),
            'notes': forms.TextInput(attrs={'class': BASE, 'placeholder': 'Optional notes'}),
        }
    def clean(self):
        data = super().clean()
        for key in ('actual_revenue', 'actual_expenses'):
            if data.get(key) is not None and data[key] < 0:
                self.add_error(key, 'Amount cannot be negative.')
        return data

class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['decision', 'comments']
        widgets = {
            'decision': forms.Select(attrs={'class': BASE}),
            'comments': forms.Textarea(attrs={'class': BASE, 'rows': 4, 'placeholder': 'Explain the review decision and any next steps.'}),
        }
    def clean_decision(self):
        value = self.cleaned_data['decision']
        if value not in {Application.Status.REVIEW, Application.Status.REVISION, Application.Status.APPROVED, Application.Status.REJECTED}:
            raise forms.ValidationError('Choose a valid review status.')
        return value

class SchemeForm(forms.ModelForm):
    class Meta:
        model = GovernmentScheme
        fields = ['name', 'ministry', 'description', 'applicable_sectors', 'eligibility', 'benefits', 'required_documents', 'official_url', 'max_project_cost', 'is_active', 'last_verified']
        widgets = {
            'name': forms.TextInput(attrs={'class': BASE}), 'ministry': forms.TextInput(attrs={'class': BASE}),
            'description': forms.Textarea(attrs={'class': BASE, 'rows': 3}), 'applicable_sectors': forms.Textarea(attrs={'class': BASE, 'rows': 2, 'placeholder': '["dairy", "grocery"]'}),
            'eligibility': forms.Textarea(attrs={'class': BASE, 'rows': 3, 'placeholder': '["Eligibility condition"]'}),
            'benefits': forms.Textarea(attrs={'class': BASE, 'rows': 3}), 'required_documents': forms.Textarea(attrs={'class': BASE, 'rows': 3, 'placeholder': '["Aadhaar", "PAN"]'}),
            'official_url': forms.URLInput(attrs={'class': BASE}), 'max_project_cost': forms.NumberInput(attrs={'class': BASE, 'min': '0', 'step': '0.01'}),
            'last_verified': forms.DateInput(attrs={'type': 'date', 'class': BASE}),
        }
