# -*- coding: utf-8 -*-
"""Admin and Voiceprints Management router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register voiceprints and administrative endpoints."""
    app.router.add_get("/api/voices", srv.api_voices)
    app.router.add_get("/api/voiceprints", srv.api_voiceprints)
    app.router.add_post("/api/voiceprints", srv.api_voiceprint_add)
    app.router.add_delete("/api/voiceprints/{id}", srv.api_voiceprint_delete)
    app.router.add_post("/api/voiceprints/delete_all", srv.api_voiceprints_delete_all)
