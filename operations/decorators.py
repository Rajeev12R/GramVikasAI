from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect

def staff_required(view_func):
    def check(user):
        return user.is_authenticated and user.is_staff
    return user_passes_test(check, login_url="login")(view_func)
