from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient


class AuthAPITests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user(username="alice", password="correct-horse")
        self.client = APIClient()

    def test_login_emits_token_and_verify_accepts_it(self):
        response = self.client.post(
            "/api/token/",
            {"username": "alice", "password": "correct-horse"},
            format="json",
            HTTP_X_REQUEST_ID="auth-test-1",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Request-ID"], "auth-test-1")
        token = response.json()["access_token"]
        verified = self.client.get("/api/verify/", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(verified.status_code, 200)
        self.assertEqual(verified.json()["user_id"], str(get_user_model().objects.get(username="alice").pk))

    def test_invalid_credentials_do_not_issue_a_token(self):
        response = self.client.post(
            "/api/token/",
            {"username": "alice", "password": "wrong"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_health_checks_database_and_liveness_is_independent(self):
        self.assertEqual(self.client.get("/health/").status_code, 200)
        self.assertEqual(self.client.get("/health/live/").json(), {"status": "alive"})

    def test_prometheus_metrics_endpoint_is_exposed(self):
        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        self.assertIn("django_http_requests_total", response.content.decode())
