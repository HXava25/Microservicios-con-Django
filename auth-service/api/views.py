from django.contrib.auth import authenticate
from django.conf import settings
from django.db import DatabaseError, connections
from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny

from api.tokens import TokenError, decode_token, issue_token as create_token


@api_view(["POST"])
@permission_classes([AllowAny])
def issue_token(request):
    username = request.data.get("username", "")
    password = request.data.get("password", "")
    if not isinstance(username, str) or not isinstance(password, str) or not username or not password:
        return JsonResponse({"error": "username and password are required"}, status=400)

    user = authenticate(request=request, username=username, password=password)
    if user is None or not user.is_active:
        return JsonResponse({"error": "Invalid credentials"}, status=401)

    return JsonResponse(
        {
            "access_token": create_token(user.pk),
            "token_type": "Bearer",
            "expires_in": settings.JWT_TTL_SECONDS,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def verify_token(request):
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return JsonResponse({"error": "Bearer token required"}, status=401)
    try:
        payload = decode_token(header[7:])
    except TokenError as exc:
        return JsonResponse({"error": str(exc)}, status=401)
    return JsonResponse({"valid": True, "user_id": payload["sub"]})


def health(request):
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "healthy", "database": "connected"})
    except DatabaseError:
        return JsonResponse({"status": "unhealthy", "database": "disconnected"}, status=503)


def liveness(request):
    return JsonResponse({"status": "alive"})
