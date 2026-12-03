import time
import uuid
from unittest.mock import patch

import jwt
import requests
from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient

from catalog.models import Product


class CatalogAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.token = jwt.encode(
            {
                "sub": "42",
                "iat": int(time.time()),
                "exp": int(time.time()) + 600,
                "jti": uuid.uuid4().hex,
                "iss": settings.JWT_ISSUER,
            },
            settings.JWT_SECRET,
            algorithm="HS256",
        )
        Product.objects.create(name="Libro", description="Prueba", price="9.99")

    def test_products_require_valid_bearer_and_return_catalog(self):
        self.assertEqual(self.client.get("/api/products/").status_code, 401)
        response = self.client.get(
            "/api/products/",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            HTTP_X_REQUEST_ID="catalog-test-1",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["X-Request-ID"], "catalog-test-1")
        names = {item["name"] for item in response.json()["products"]}
        self.assertIn("Libro", names)

    @patch("catalog.views.call_auth_service")
    def test_session_forwards_token_and_request_id(self, call_auth_service):
        call_auth_service.return_value.status_code = 200
        call_auth_service.return_value.json.return_value = {"valid": True, "user_id": "42"}
        response = self.client.get(
            "/api/session/",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
            HTTP_X_REQUEST_ID="trace-42",
        )
        self.assertEqual(response.status_code, 200)
        call_auth_service.assert_called_once_with("/api/verify/", self.token, "trace-42")

    @patch("catalog.views.call_auth_service")
    def test_auth_dependency_outage_returns_service_unavailable(self, call_auth_service):
        call_auth_service.side_effect = requests.Timeout()
        response = self.client.get(
            "/api/session/", HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(response.status_code, 503)

    @patch("catalog.views.call_auth_service")
    def test_auth_dependency_rate_limit_is_returned_to_client(self, call_auth_service):
        call_auth_service.return_value.status_code = 429
        response = self.client.get(
            "/api/session/", HTTP_AUTHORIZATION=f"Bearer {self.token}"
        )
        self.assertEqual(response.status_code, 429)

    def test_expired_or_invalid_token_is_rejected(self):
        response = self.client.get("/api/products/", HTTP_AUTHORIZATION="Bearer invalid")
        self.assertEqual(response.status_code, 401)

        expired = jwt.encode(
            {
                "sub": "42",
                "iat": int(time.time()) - 120,
                "exp": int(time.time()) - 60,
                "jti": uuid.uuid4().hex,
                "iss": settings.JWT_ISSUER,
            },
            settings.JWT_SECRET,
            algorithm="HS256",
        )
        response = self.client.get(
            "/api/products/", HTTP_AUTHORIZATION=f"Bearer {expired}"
        )
        self.assertEqual(response.status_code, 401)

    def test_prometheus_metrics_endpoint_is_exposed(self):
        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        self.assertIn("django_http_requests_total", response.content.decode())
