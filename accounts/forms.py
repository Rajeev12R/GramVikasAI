from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.models import User


class RegisterForm(forms.Form):
    """Simple entrepreneur signup with username, optional email, and a 4+ char password."""

    username = forms.CharField(
        max_length=150,
        error_messages={"required": "Please enter a username."},
    )
    email = forms.EmailField(required=False)
    password = forms.CharField(
        min_length=4,
        widget=forms.PasswordInput,
        error_messages={
            "required": "Please enter a password.",
            "min_length": "Password must be at least 4 characters long.",
        },
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if not username:
            raise forms.ValidationError("Please enter a valid username.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken. Please try another.")
        return username

    def clean_email(self):
        return (self.cleaned_data.get("email") or "").strip().lower()

    def save(self):
        return User.objects.create_user(
            username=self.cleaned_data["username"],
            email=self.cleaned_data["email"],
            password=self.cleaned_data["password"],
        )


class LoginForm(forms.Form):
    """Flexible login accepting username (case-insensitive) or email."""

    username = forms.CharField(
        max_length=150,
        error_messages={"required": "Please enter your username or email."},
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
        identifier = (cleaned_data.get("username") or "").strip()
        password = cleaned_data.get("password")

        if identifier and password:
            user = authenticate(self.request, username=identifier, password=password)
            if user is None:
                matched_user = (
                    User.objects.filter(username__iexact=identifier).first()
                    or User.objects.filter(email__iexact=identifier).first()
                )
                if matched_user is not None:
                    user = authenticate(self.request, username=matched_user.username, password=password)

            if user is None:
                raise forms.ValidationError("Incorrect username/email or password. Please try again.")
            if not user.is_active:
                raise forms.ValidationError("This account is inactive.")
            self.user_cache = user

        return cleaned_data

    def get_user(self):
        return self.user_cache
