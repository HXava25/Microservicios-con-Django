import os
import sys
import uuid

import requests


AUTH_URL = os.getenv("AUTH_URL", "http://localhost:18000").rstrip("/")
CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:18001").rstrip("/")
USERNAME = os.getenv("DEMO_USERNAME", "demo")
PASSWORD = os.getenv("DEMO_PASSWORD", "change-me-local-only")
TIMEOUT = (2, 5)


def report_response(label, response):
    print(f"{label}: HTTP {response.status_code}")
    print(f"  X-Request-ID: {response.headers.get('X-Request-ID', 'missing')}")
    try:
        body = response.json()
        if "access_token" in body:
            body["access_token"] = "<redacted>"
        print(f"  Body: {body}")
    except requests.exceptions.JSONDecodeError:
        print(f"  Body: {response.text[:300]}")


def main():
    request_id = uuid.uuid4().hex
    try:
        login = requests.post(
            f"{AUTH_URL}/api/token/",
            json={"username": USERNAME, "password": PASSWORD},
            headers={"X-Request-ID": request_id},
            timeout=TIMEOUT,
        )
        report_response("Login", login)
        if login.status_code != 200:
            return 1

        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}", "X-Request-ID": request_id}
        report_response(
            "Catálogo",
            requests.get(f"{CATALOG_URL}/api/products/", headers=headers, timeout=TIMEOUT),
        )
        report_response(
            "Validación inter-servicio",
            requests.get(f"{CATALOG_URL}/api/session/", headers=headers, timeout=TIMEOUT),
        )
        report_response(
            "Sin token (se espera 401)",
            requests.get(f"{CATALOG_URL}/api/products/", timeout=TIMEOUT),
        )
        return 0
    except (requests.ConnectionError, requests.Timeout) as exc:
        print(f"No se pudo completar la solicitud: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
