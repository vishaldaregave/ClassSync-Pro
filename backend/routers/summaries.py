# -*- coding: utf-8 -*-
"""AI Summaries, Translations, Q&A, and Meeting Minutes router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register AI summarization, exams, study Q&A, and translation routes."""
    app.router.add_post("/api/summarize", srv.api_summarize)
    app.router.add_post("/api/course/summary", srv.api_course_summary)
    app.router.add_post("/api/course/exam", srv.api_course_exam)
    app.router.add_post("/api/course/mock", srv.api_course_mock)
    app.router.add_post("/api/study", srv.api_study)
    app.router.add_get("/api/study/jobs/{job_id}", srv.api_study_job)
    app.router.add_delete("/api/study/jobs/{job_id}", srv.api_study_job)
    app.router.add_post("/api/ask", srv.api_ask)
    app.router.add_post("/api/translate", srv.api_translate)
    app.router.add_post("/api/meeting/minutes", srv.api_meeting_minutes)
