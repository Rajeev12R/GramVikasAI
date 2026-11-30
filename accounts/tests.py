from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class SimplifiedAuthTests(TestCase):

    def test_register_with_simple_password_and_no_email(self):
        """Users can sign up with just username + simple 4-char password (no email/confirm needed)."""
        response = self.client.post(
            reverse("register"),
            {"username": "ramesh", "password": "1234"},
        )
        self.assertRedirects(response, reverse("home"))
        self.assertTrue(User.objects.filter(username="ramesh").exists())

    def test_register_rejects_short_password_under_4_chars(self):
        response = self.client.post(
            reverse("register"),
            {"username": "suresh", "password": "123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="suresh").exists())

    def test_login_case_insensitive_username_and_email(self):
        User.objects.create_user(username="kisanUser", email="kisan@example.com", password="1234")

        # Case-insensitive username login
        resp1 = self.client.post(
            reverse("login"),
            {"username": "KISANUSER", "password": "1234"},
        )
        self.assertRedirects(resp1, reverse("home"))
        self.client.logout()

        # Email login
        resp2 = self.client.post(
            reverse("login"),
            {"username": "kisan@example.com", "password": "1234"},
        )
        self.assertRedirects(resp2, reverse("home"))
