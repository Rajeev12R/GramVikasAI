import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import AdvisorySession, ChatMessage
from .structuring import build_structuring_snapshot, calculate_emi


class StructuringEngineTests(TestCase):

    def test_calculate_emi_positive(self):
        emi = calculate_emi(Decimal("80000"), Decimal("10"), 24)
        self.assertGreater(emi, Decimal("3600"))
        self.assertLess(emi, Decimal("3750"))

    def test_structuring_snapshot_recommends_safe_loan_and_gap_schemes(self):
        session = AdvisorySession(
            business_idea="2-Buffalo Dairy",
            sector="dairy",
            village="Nabha",
            district="Patiala",
            state="Punjab",
            own_capital=Decimal("40000"),
            total_setup_cost=Decimal("120000"),
            expected_monthly_sales=Decimal("35000"),
            monthly_operating_costs=Decimal("14000"),
            loan_tenure_months=24,
            annual_interest_rate=Decimal("10"),
        )
        snap = build_structuring_snapshot(session)
        self.assertTrue(snap["ready"])
        self.assertEqual(snap["capital_gap"], 80000)
        self.assertEqual(snap["monthly_operating_profit"], 21000)
        self.assertEqual(snap["safe_emi_limit"], 8400)
        self.assertEqual(len(snap["scenarios"]), 3)
        self.assertTrue(len(snap["matched_schemes"]) >= 1)


class WorkbenchViewsTests(TestCase):

    def test_homepage_renders_cleanly(self):
        response = self.client.get(reverse("advisor:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Open AI Workbench")

    def test_workbench_opens_without_login_wall(self):
        response = self.client.get(reverse("advisor:workbench"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(AdvisorySession.objects.count(), 1)
        self.assertEqual(ChatMessage.objects.count(), 1)
        self.assertContains(response, "AI Business Advisor")

    def test_new_session_reuses_empty_draft(self):
        self.client.get(reverse("advisor:workbench"))
        self.assertEqual(AdvisorySession.objects.count(), 1)

        res1 = self.client.get(reverse("advisor:new_session"))
        res2 = self.client.get(reverse("advisor:new_session"))
        self.assertEqual(res1.status_code, 302)
        self.assertEqual(res2.status_code, 302)
        self.assertEqual(AdvisorySession.objects.count(), 1)

    @patch("advisor.ai_engine._call_gemini", return_value=None)
    def test_chat_api_extracts_plain_english_numbers_offline(self, _mock_gemini):
        self.client.get(reverse("advisor:workbench"))
        session = AdvisorySession.objects.first()

        res = self.client.post(
            reverse("advisor:chat_api", kwargs={"session_id": session.id}),
            data=json.dumps({
                "message": "I want to start a dairy in Patiala, Punjab. I have ₹40,000, setup needs ₹1.2 lakh, expecting ₹35,000 sales and ₹14,000 expenses."
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["snapshot"]["ready"])
        self.assertEqual(data["snapshot"]["capital_gap"], 80000)
        self.assertEqual(data["fields"]["sector"], "dairy")
        self.assertIn("market_grounding", data["insights"])

    @patch("advisor.ai_engine._call_gemini")
    def test_off_topic_and_greetings_consume_zero_llm_tokens(self, mock_gemini):
        self.client.get(reverse("advisor:workbench"))
        session = AdvisorySession.objects.first()

        res_greet = self.client.post(
            reverse("advisor:chat_api", kwargs={"session_id": session.id}),
            data=json.dumps({"message": "HI how are you"}),
            content_type="application/json",
        )
        self.assertEqual(res_greet.status_code, 200)
        self.assertIn("doing great", res_greet.json()["reply"])
        mock_gemini.assert_not_called()

        res_off = self.client.post(
            reverse("advisor:chat_api", kwargs={"session_id": session.id}),
            data=json.dumps({"message": "who is the prime minister of india"}),
            content_type="application/json",
        )
        self.assertEqual(res_off.status_code, 200)
        self.assertIn("only help with rural business planning", res_off.json()["reply"])
        mock_gemini.assert_not_called()

    def test_session_dossier_renders_checklist_and_grounding(self):
        self.client.get(reverse("advisor:workbench"))
        session = AdvisorySession.objects.first()
        session.business_idea = "2-Buffalo Dairy"
        session.sector = "dairy"
        session.district = "Patiala"
        session.state = "Punjab"
        session.own_capital = Decimal("40000")
        session.total_setup_cost = Decimal("120000")
        session.expected_monthly_sales = Decimal("35000")
        session.monthly_operating_costs = Decimal("14000")
        session.save()

        res = self.client.get(reverse("advisor:session_dossier", kwargs={"session_id": session.id}))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Bank-Visit Document Checklist")
        self.assertContains(res, "Hyper-Local Market Grounding")

    def test_update_workbench_api_recalculates(self):
        self.client.get(reverse("advisor:workbench"))
        session = AdvisorySession.objects.first()

        res = self.client.post(
            reverse("advisor:update_workbench_api", kwargs={"session_id": session.id}),
            data=json.dumps({
                "business_idea": "Kirana Store",
                "sector": "grocery",
                "district": "Barabanki",
                "state": "UP",
                "own_capital": 50000,
                "total_setup_cost": 90000,
                "expected_monthly_sales": 65000,
                "monthly_operating_costs": 48000,
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["snapshot"]["ready"])
        self.assertEqual(data["snapshot"]["capital_gap"], 40000)
        self.assertEqual(data["snapshot"]["monthly_operating_profit"], 17000)


class AdminPortalTests(TestCase):

    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(username="adminuser", password="password123", is_staff=True)
        self.regular = User.objects.create_user(username="farmer1", password="password123")
        self.session = AdvisorySession.objects.create(
            user=self.regular,
            title="Dairy · Patiala",
            business_idea="2-Buffalo Dairy",
            sector="dairy",
            district="Patiala",
            state="Punjab",
        )

    def test_non_staff_cannot_access_admin_portal(self):
        res = self.client.get(reverse("advisor:admin_portal"))
        self.assertEqual(res.status_code, 302)

        self.client.login(username="farmer1", password="password123")
        res2 = self.client.get(reverse("advisor:admin_portal"))
        self.assertEqual(res2.status_code, 302)

    def test_staff_can_view_portal_inspect_session_and_toggle_user(self):
        self.client.login(username="adminuser", password="password123")

        res = self.client.get(reverse("advisor:admin_portal"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "2-Buffalo Dairy")

        res_detail = self.client.get(
            reverse("advisor:admin_session_detail", kwargs={"session_id": self.session.id})
        )
        self.assertEqual(res_detail.status_code, 200)
        self.assertNotContains(res_detail, "Conversation Transcript")

        res_toggle = self.client.post(
            reverse("advisor:admin_toggle_user", kwargs={"user_id": self.regular.id})
        )
        self.assertRedirects(res_toggle, reverse("advisor:admin_portal"))
        self.regular.refresh_from_db()
        self.assertFalse(self.regular.is_active)
