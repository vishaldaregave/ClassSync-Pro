# -*- coding: utf-8 -*-
"""ASR Provider Capabilities and Term Learning router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register ASR provider capabilities, languages, and learned terms."""
    app.router.add_get("/api/asr/providers", srv.api_asr_providers)
    app.router.add_get("/api/asr/languages", srv.api_asr_languages)
    app.router.add_get("/api/asr/active", srv.api_asr_active)
    app.router.add_post("/api/terms/learn", srv.api_learn_term)
