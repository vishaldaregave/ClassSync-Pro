# -*- coding: utf-8 -*-
"""OCR, Document Parsing, and Slides router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register OCR document uploads and slide converter routes."""
    app.router.add_post("/api/import/timetable-pdf", srv.api_import_timetable_pdf)
    app.router.add_post("/api/syllabus/upload", srv.api_syllabus_upload)
    app.router.add_post("/api/meeting/slides", srv.api_meeting_slides)
