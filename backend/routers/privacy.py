# -*- coding: utf-8 -*-
"""DPDP and CERT-In Privacy & Statutory Controls router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register privacy, consent, grievance, and retention endpoints."""
    app.router.add_get("/api/privacy/notices", srv.api_privacy_notices)
    app.router.add_get("/api/privacy/consent", srv.api_privacy_consent_get)
    app.router.add_post("/api/privacy/consent", srv.api_privacy_consent_post)
    app.router.add_post("/api/privacy/consent/withdraw", srv.api_privacy_consent_withdraw)
    app.router.add_post("/api/privacy/guardian/request", srv.api_privacy_guardian_request)
    app.router.add_post("/api/privacy/guardian/verify", srv.api_privacy_guardian_verify)
    app.router.add_get("/api/privacy/export", srv.api_privacy_export)
    app.router.add_post("/api/privacy/erasure", srv.api_privacy_erasure)
    app.router.add_get("/api/privacy/grievance", srv.api_privacy_grievance_list)
    app.router.add_post("/api/privacy/grievance", srv.api_privacy_grievance_create)
    app.router.add_get("/api/privacy/nomination", srv.api_privacy_nomination_get)
    app.router.add_post("/api/privacy/nomination", srv.api_privacy_nomination_post)
    app.router.add_get("/api/privacy/breach/register", srv.api_privacy_breach_register)
    app.router.add_post("/api/privacy/breach/report", srv.api_privacy_breach_report)
    app.router.add_post("/api/privacy/retention/purge", srv.api_privacy_retention_purge)
    app.router.add_get("/api/privacy/retention/warnings", srv.api_privacy_retention_warnings)
