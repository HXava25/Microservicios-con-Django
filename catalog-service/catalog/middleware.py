import re
import uuid

from django.http import JsonResponse

from catalog.tokens import TokenError, decode_token


REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        supplied = request.headers.get("X-Request-ID", "")
        request.request_id = supplied if REQUEST_ID_PATTERN.fullmatch(supplied) else uuid.uuid4().hex
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        return response


class JWTAuthenticationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/"):
            return self.get_response(request)

        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return JsonResponse({"error": "Bearer token required"}, status=401)

        try:
            request.jwt_payload = decode_token(header[7:])
        except TokenError as exc:
            return JsonResponse({"error": str(exc)}, status=401)

        request.user_id = request.jwt_payload["sub"]
        return self.get_response(request)
