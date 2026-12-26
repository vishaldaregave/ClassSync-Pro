# -*- coding: utf-8 -*-
"""Meeting Files, Class Files, and Meeting History router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register meeting and classroom file library endpoints."""
    app.router.add_get("/api/meeting/files", srv.api_meeting_files)
    app.router.add_post("/api/meeting/files", srv.api_meeting_file_upload)
    app.router.add_get("/api/meeting/files/{id}", srv.api_meeting_file_get)
    app.router.add_delete("/api/meeting/files/{id}", srv.api_meeting_file_delete)
    app.router.add_get("/api/class/files", srv.api_class_files)
    app.router.add_post("/api/class/files", srv.api_class_file_upload)
    app.router.add_get("/api/class/files/{id}", srv.api_class_file_get)
    app.router.add_delete("/api/class/files/{id}", srv.api_class_file_delete)
    app.router.add_get("/api/meeting/history", srv.api_meeting_history)
    app.router.add_post("/api/meeting/history", srv.api_meeting_history_save)
    app.router.add_delete("/api/meeting/history/{id}", srv.api_meeting_history_delete)
