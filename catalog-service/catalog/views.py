import requests
from django.conf import settings
from django.db import DatabaseError, connections
from django.http import JsonResponse
from rest_framework.decorators import api_view

from catalog.models import Product
from catalog.utils.client import call_auth_service


@api_view(["GET"])
def products(request):
    result = list(
        Product.objects.filter(available=True).values(
            "id", "name", "description", "price", "available"
        )
    )
    return JsonResponse({"products": result}, safe=True)


@api_view(["GET"])
def session_info(request):
    token = request.headers["Authorization"][7:]
    try:
        upstream = call_auth_service("/api/verify/", token, request.request_id)
    except requests.RequestException:
        return JsonResponse({"error": "Authentication service unavailable"}, status=503)

    if upstream.status_code == 429:
        return JsonResponse({"error": "Authentication service rate limit exceeded"}, status=429)
    if upstream.status_code >= 500:
        return JsonResponse({"error": "Authentication service unavailable"}, status=503)
    if upstream.status_code != 200:
        return JsonResponse({"error": "Authentication service rejected the token"}, status=401)
    return JsonResponse({"session": upstream.json()})


def health(request):
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse(
            {"status": "unhealthy", "database": "disconnected"}, status=503
        )

    try:
        response = requests.get(
            f"{settings.AUTH_SERVICE_URL}/health/",
            timeout=(0.5, 1),
        )
    except requests.RequestException:
        return JsonResponse(
            {"status": "unhealthy", "database": "connected", "auth_service": "unavailable"},
            status=503,
        )
    if response.status_code != 200:
        return JsonResponse(
            {"status": "unhealthy", "database": "connected", "auth_service": "unhealthy"},
            status=503,
        )
    return JsonResponse(
        {"status": "healthy", "database": "connected", "auth_service": "connected"}
    )


def liveness(request):
    return JsonResponse({"status": "alive"})
