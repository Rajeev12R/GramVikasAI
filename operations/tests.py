from datetime import date
from django.contrib.auth import get_user_model
from django.test import TestCase
from businesses.models import BusinessProfile
from finance.models import FinancialPlan
from advisory.models import AdvisoryReport
from .models import FeasibilityApplication, BusinessPerformance, GovernmentScheme

User = get_user_model()

class OperationsWorkflowTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="founder", password="testpass123")
        self.staff = User.objects.create_user(username="operator", password="testpass123", is_staff=True)
        self.business = BusinessProfile.objects.create(owner=self.owner, business_name="Village Dairy", business_type="dairy", village="Rampur", district="Ludhiana", state="Punjab", available_capital=200000)
        self.plan = FinancialPlan.objects.create(business=self.business, monthly_revenue=50000, monthly_fixed_costs=12000, variable_cost_ratio="0.30", loan_amount=0, annual_interest_rate=0, loan_tenure_months=12)
        self.report = AdvisoryReport.objects.create(financial_plan=self.plan, advisory_summary="Test feasibility summary")

    def test_entrepreneur_cannot_open_admin_workspace(self):
        self.client.login(username="founder", password="testpass123")
        response = self.client.get("/operations/admin/")
        self.assertEqual(response.status_code, 302)

    def test_staff_can_open_admin_workspace(self):
        self.client.login(username="operator", password="testpass123")
        response = self.client.get("/operations/admin/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Platform overview")

    def test_owner_can_submit_report_for_review(self):
        self.client.login(username="founder", password="testpass123")
        response = self.client.post(f"/operations/applications/submit/{self.report.pk}/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(FeasibilityApplication.objects.filter(report=self.report, applicant=self.owner, status="submitted").exists())

    def test_staff_review_notifies_applicant(self):
        application = FeasibilityApplication.objects.create(report=self.report, applicant=self.owner)
        self.client.login(username="operator", password="testpass123")
        response = self.client.post(f"/operations/admin/applications/{application.pk}/", {"status": "revision", "review_note": "Please clarify monthly costs."})
        self.assertEqual(response.status_code, 302)
        application.refresh_from_db()
        self.assertEqual(application.status, "revision")
        self.assertEqual(self.owner.gramvikas_notifications.count(), 1)

    def test_performance_entry_calculates_actual_profit(self):
        entry = BusinessPerformance.objects.create(business=self.business, month=date(2026, 11, 1), actual_revenue=45000, actual_expenses=32000)
        self.assertEqual(entry.actual_profit, 13000)

    def test_entrepreneur_workflow_pages_render(self):
        self.client.login(username="founder", password="testpass123")
        for url in [
            "/operations/applications/",
            f"/operations/business/{self.business.pk}/performance/",
            f"/operations/finance/what-if/{self.plan.pk}/",
            "/operations/schemes/",
            "/operations/notifications/",
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_staff_management_pages_render(self):
        self.client.login(username="operator", password="testpass123")
        for url in [
            "/operations/admin/users/",
            "/operations/admin/businesses/",
            "/operations/admin/applications/",
            "/operations/admin/schemes/",
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_scheme_library_model(self):
        scheme = GovernmentScheme.objects.create(name="Test Scheme", short_description="Test", is_active=True)
        self.assertTrue(scheme.is_active)
