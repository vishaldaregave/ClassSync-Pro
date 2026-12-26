# -*- coding: utf-8 -*-
"""Tags and Global User Settings router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register tags and settings endpoints."""
    app.router.add_get("/api/tags", srv.api_get_tags)
    app.router.add_post("/api/tags", srv.api_save_tags)
    app.router.add_get("/api/settings", srv.api_get_settings)
    app.router.add_post("/api/settings", srv.api_save_settings)
