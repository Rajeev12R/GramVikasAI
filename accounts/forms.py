from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User


class RegisterForm(forms.Form):
    """Email-based signup enforcing unique email and 4+ char password."""

    email = forms.EmailField(
        required=True,
        error_messages={
            "required": "Please enter your email address.",
            "invalid": "Please enter a valid email address.",
        },
    )
    password = forms.CharField(
        min_length=4,
        widget=forms.PasswordInput,
        error_messages={
            "required": "Please enter a password.",
            "min_length": "Password must be at least 4 characters long.",
        },
    )

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Please sign in.")
        return email

    def save(self):
        email = self.cleaned_data["email"]
        base_username = email[:140]
        username = base_username
        counter = 1
        while User.objects.filter(username__iexact=username).exists():
            username = f"{base_username[:135]}_{counter}"
            counter += 1

        return User.objects.create_user(
            username=username,
            email=email,
            password=self.cleaned_data["password"],
        )


class LoginForm(forms.Form):
    """Email-based login (case-insensitive)."""

    email = forms.EmailField(
        required=True,
        error_messages={
            "required": "Please enter your email address.",
            "invalid": "Please enter a valid email address.",
        },
    )
    password = forms.CharField(
        widget=forms.PasswordInput,
        error_messages={"required": "Please enter your password."},
    )

    def __init__(self, *args, request=None, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        email = (cleaned_data.get("email") or "").strip().lower()
        password = cleaned_data.get("password")

        if email and password:
            matched_user = User.objects.filter(email__iexact=email).first()
            user = (
                authenticate(self.request, username=matched_user.username, password=password)
                if matched_user is not None
                else None
            )

            if user is None:
                raise forms.ValidationError("Incorrect email or password. Please try again.")
            if not user.is_active:
                raise forms.ValidationError("This account is inactive.")
            self.user_cache = user

        return cleaned_data

    def get_user(self):
        return self.user_cache
