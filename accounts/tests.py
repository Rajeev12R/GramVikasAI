from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class EmailAuthTests(TestCase):

    def test_register_with_email_and_simple_password(self):
        response = self.client.post(
            reverse("register"),
            {"email": "Ramesh@Example.com", "password": "1234"},
        )
        self.assertRedirects(response, reverse("advisor:workbench"))
        self.assertTrue(User.objects.filter(email="ramesh@example.com").exists())

    def test_register_rejects_duplicate_email_case_insensitive(self):
        User.objects.create_user(username="u1", email="ramesh@example.com", password="1234")
        response = self.client.post(
            reverse("register"),
            {"email": "RAMESH@EXAMPLE.COM", "password": "1234"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.filter(email__iexact="ramesh@example.com").count(), 1)

    def test_register_rejects_short_password_under_4_chars(self):
        response = self.client.post(
            reverse("register"),
            {"email": "suresh@example.com", "password": "123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="suresh@example.com").exists())

    def test_login_with_email_case_insensitive(self):
        User.objects.create_user(username="kisanUser", email="kisan@example.com", password="1234")

        resp = self.client.post(
            reverse("login"),
            {"email": "KISAN@EXAMPLE.COM", "password": "1234"},
        )
        self.assertRedirects(resp, reverse("advisor:workbench"))
