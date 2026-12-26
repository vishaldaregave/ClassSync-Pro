# -*- coding: utf-8 -*-
"""Timetable, Bell Schedule, and Course Syllabus router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register timetable and syllabus endpoints."""
    app.router.add_get("/api/timetable/bell-schedule", srv.api_get_bell_schedule)
    app.router.add_post("/api/timetable/bell-schedule", srv.api_save_bell_schedule)
    app.router.add_post("/api/timetable/import-csv", srv.api_timetable_import_csv)
    app.router.add_post("/api/timetable/import-ics", srv.api_timetable_import_ics)
    app.router.add_post("/api/import/timetable", srv.api_import_timetable)
    app.router.add_get("/api/schedule", srv.api_get_schedule)
    app.router.add_post("/api/schedule", srv.api_save_schedule)
    app.router.add_get("/api/syllabus", srv.api_syllabus_list)
    app.router.add_get("/api/syllabus/schools", srv.api_syllabus_schools)
    app.router.add_get("/api/syllabus/official/{school}/{course}", srv.api_syllabus_official_pdf)
    app.router.add_get("/api/syllabus/page/{school}/{course}", srv.api_syllabus_official_page)
    app.router.add_get("/api/syllabus/{name}", srv.api_syllabus_get)
