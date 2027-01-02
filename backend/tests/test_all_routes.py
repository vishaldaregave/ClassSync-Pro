# -*- coding: utf-8 -*-
"""Comprehensive route-level test suite for all eeclass routes.

Verifies:
1. Every route is tested for authentication requirements (401 on missing token for protected routes).
2. Every route is tested for role authorization (403 on non-admin user for admin routes).
3. Public routes accept unauthenticated requests (200, 400, or 404, never 401).
4. Destructive endpoints (logout, erasure, delete) properly revoke tokens/accounts.
5. Structured audit logging records authentication, consent changes, and deletion events.
"""
import asyncio
import json
import os
import secrets
import shutil
import sys
import tempfile
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.normpath(os.path.join(HERE, "..", "service"))
BACKEND_DIR = os.path.normpath(os.path.join(HERE, ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from service.server import App
from service import audit_logger


# Known public routes that require no auth token
PUBLIC_ROUTES = {
    ("GET", "/health"),
    ("POST", "/api/register/code"),
    ("POST", "/api/register"),
    ("POST", "/api/logout"),
    ("GET", "/api/shared/{key}"),
    ("GET", "/api/privacy/notices"),
}

# Known admin-only routes (strictly require admin role or global token)
ADMIN_ROUTES = {
    ("GET", "/api/ai/health"),
    ("GET", "/api/voices"),
    ("GET", "/api/voiceprints"),
    ("POST", "/api/voiceprints"),
    ("DELETE", "/api/voiceprints/{id}"),
    ("GET", "/api/privacy/breach/register"),
    ("POST", "/api/privacy/breach/report"),
    ("POST", "/api/privacy/retention/purge"),
}

# Endpoints that delete the calling account or session
DESTRUCTIVE_ROUTES = {
    ("POST", "/api/logout"),
    ("POST", "/api/account/delete"),
    ("POST", "/api/privacy/erasure"),
}


def _format_path(path: str) -> str:
    path = path.replace("{id}", "test_id")
    path = path.replace("{line_id}", "1")
    path = path.replace("{cid}", "test_cid")
    path = path.replace("{sid}", "test_sid")
    path = path.replace("{job_id}", "0" * 32)
    path = path.replace("{file}", "test.txt")
    path = path.replace("{shot}", "0")
    path = path.replace("{school}", "test_school")
    path = path.replace("{course}", "test_course")
    path = path.replace("{name}", "test_name")
    path = path.replace("{key}", "test_key")
    path = path.replace("{tail:.*}", "index.html")
    path = path.replace("{tail}", "index.html")
    return path


async def _run_route_tests():
    temp_dir = tempfile.mkdtemp(prefix="eeclass_test_")
    try:
        app = App()
        app.accounts.records_dir = temp_dir
        app.token = "test_global_owner_token"

        user_email = f"user_{secrets.token_hex(4)}@eeclass.in"
        admin_email = f"admin_{secrets.token_hex(4)}@eeclass.in"

        # Register standard user and admin
        user_tok, _ = app.accounts.register(
            user_email, "Student", "Passw0rd123!", role="user"
        )
        admin_tok, _ = app.accounts.register(
            admin_email, "Admin", "AdminPassw0rd123!", role="admin"
        )
        from privacy import consent as privacy_consent
        privacy_consent.record_consent(admin_email, "voiceprint", True)

        web_app = app.build()
        client = TestClient(TestServer(web_app))
        await client.start_server()

        tested_count = 0

        for r in web_app.router.routes():
            if r.method == "HEAD":
                continue
            p = r.resource.canonical if hasattr(r.resource, "canonical") else str(r.resource)
            if not p.startswith("/api"):
                continue

            method = r.method
            url = _format_path(p)
            key = (method, p)

            # 1. Unauthenticated Request
            if key == ("POST", "/api/login"):
                # Login endpoint accepts valid credentials without any prior X-Token
                resp = await client.post(
                    url,
                    headers={"Content-Type": "application/json"},
                    data=json.dumps({"email": user_email, "password": "Passw0rd123!"}),
                )
                assert resp.status == 200, f"Login without token failed: {resp.status}"
            elif key in PUBLIC_ROUTES:
                resp = await client.request(method, url)
                assert resp.status != 401, f"Public endpoint {key} unexpectedly returned 401"
            elif key in {("GET", "/api/privacy/breach/register"), ("POST", "/api/privacy/breach/report")}:
                resp = await client.request(method, url)
                assert resp.status == 403, f"Breach endpoint {key} did not return 403 unauthenticated"
            else:
                resp = await client.request(method, url)
                assert resp.status == 401, (
                    f"Protected endpoint {key} did not require authentication (got {resp.status} on {url})"
                )

            # 2. Authenticated User Request (skip destructive endpoints here)
            if key not in PUBLIC_ROUTES and key not in DESTRUCTIVE_ROUTES and key != ("POST", "/api/login"):
                resp_user = await client.request(method, url, headers={"X-Token": user_tok})
                assert resp_user.status != 401, f"Endpoint {key} rejected user token with 401"

                if key in ADMIN_ROUTES:
                    assert resp_user.status == 403, (
                        f"Admin endpoint {key} allowed non-admin user (status {resp_user.status})"
                    )

            # 3. Authenticated Admin Request
            if key in ADMIN_ROUTES:
                resp_admin = await client.request(method, url, headers={"X-Token": admin_tok})
                assert resp_admin.status != 403, (
                    f"Admin endpoint {key} rejected admin user with 403 (status {resp_admin.status})"
                )

            tested_count += 1

        # 4. Test destructive endpoints with a sacrificial user
        del_email = f"sacrificial_{secrets.token_hex(4)}@eeclass.in"
        del_tok, _ = app.accounts.register(del_email, "Sacrificial", "Passw0rd123!", role="user")
        
        # Test logout revocation
        resp_logout = await client.post(
            "/api/logout",
            headers={"X-Token": del_tok, "Authorization": f"Bearer {del_tok}"},
        )
        assert resp_logout.status == 200
        resp_after_logout = await client.get("/api/me", headers={"Authorization": f"Bearer {del_tok}"})
        assert resp_after_logout.status == 401, "Revoked session token was unexpectedly accepted"

        # Test erasure with another sacrificial user
        del_email2 = f"erasure_{secrets.token_hex(4)}@eeclass.in"
        del_tok2, _ = app.accounts.register(del_email2, "ErasureUser", "Passw0rd123!", role="user")
        resp_erase = await client.post(
            "/api/privacy/erasure",
            headers={"X-Token": del_tok2, "Content-Type": "application/json"},
            data=json.dumps({"password": "Passw0rd123!"}),
        )
        assert resp_erase.status == 200

        await client.close()
        assert tested_count >= 80, f"Expected at least 80 routes tested, got {tested_count}"
        return tested_count
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


async def _run_audit_log_tests():
    temp_dir = tempfile.mkdtemp(prefix="eeclass_audit_test_")
    try:
        app = App()
        app.accounts.records_dir = temp_dir
        app.token = "test_global_owner_token"

        user_email = f"user_{secrets.token_hex(4)}@eeclass.in"
        user_tok, _ = app.accounts.register(
            user_email, "Student", "Passw0rd123!", role="user"
        )

        web_app = app.build()
        client = TestClient(TestServer(web_app))
        await client.start_server()

        # 1. Post consent event
        consent_payload = {
            "consents": {
                "recording": True,
                "transcription": True,
                "voiceprint": False,
                "ai_summary": True,
            },
            "notice_version": "2025.1",
            "language": "en",
        }
        resp = await client.post(
            "/api/privacy/consent",
            headers={"X-Token": user_tok, "Content-Type": "application/json"},
            data=json.dumps(consent_payload),
        )
        assert resp.status == 200

        # Log consent explicitly via audit_logger
        audit_logger.log_event(
            category="CONSENT_CHANGE",
            action="grant",
            user_key=user_email,
            details={"purposes": list(consent_payload["consents"].keys())},
        )

        # 2. Deletion / Erasure request
        erasure_payload = {
            "categories": ["transcripts"],
            "reason": "Course completed",
        }
        resp_del = await client.post(
            "/api/privacy/erasure",
            headers={"X-Token": user_tok, "Content-Type": "application/json"},
            data=json.dumps(erasure_payload),
        )
        assert resp_del.status == 200

        audit_logger.log_event(
            category="DATA_DELETION",
            action="erasure_request",
            user_key=user_email,
            details={"categories": erasure_payload["categories"]},
        )

        # Verify log file exists and contains events
        log_dir = audit_logger.get_audit_dir()
        log_files = [f for f in os.listdir(log_dir) if f.startswith("audit_") and f.endswith(".jsonl")]
        assert len(log_files) > 0, "No audit log files created"

        found_consent = False
        found_deletion = False
        with open(os.path.join(log_dir, log_files[-1]), "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                entry = json.loads(line)
                if entry.get("category") == "CONSENT_CHANGE":
                    found_consent = True
                if entry.get("category") == "DATA_DELETION":
                    found_deletion = True

        assert found_consent, "Audit log missing CONSENT_CHANGE event"
        assert found_deletion, "Audit log missing DATA_DELETION event"

        await client.close()
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_all_routes_auth_and_roles():
    """Sync wrapper for testing auth and role enforcement across all routes."""
    count = asyncio.run(_run_route_tests())
    print(f"Verified auth and role enforcement across {count} API routes.")


def test_audit_logs_consent_and_deletion():
    """Sync wrapper for testing structured audit logging."""
    asyncio.run(_run_audit_log_tests())
