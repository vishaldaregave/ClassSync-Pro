# -*- coding: utf-8 -*-
"""Recordings, Transcripts, Sessions, Shots, and Courses router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register recordings, transcripts, sessions, and sharing routes."""
    app.router.add_get("/ws", srv.ws_handler)
    app.router.add_get("/ws_meeting", srv.meeting_ws)
    app.router.add_get("/api/sessions", srv.api_sessions)
    app.router.add_get("/api/transcript/{sid}", srv.api_transcript)
    app.router.add_post(
        "/api/transcript/{sid}/translation/{line_id:\\d+}/retry",
        srv.api_retry_translation,
    )
    app.router.add_post("/api/transcript/{sid}/edit", srv.api_edit_line)
    app.router.add_get("/api/transcript/{sid}/edits", srv.api_edits)
    app.router.add_post("/api/transcript/{sid}/mark", srv.api_mark_line)
    app.router.add_post("/api/transcript/{sid}/autohighlight", srv.api_autohighlight)
    app.router.add_post("/api/transcript/{sid}/speaker", srv.api_rename_speaker)
    app.router.add_get("/api/transcript/{sid}/note", srv.api_get_note)
    app.router.add_post("/api/transcript/{sid}/note", srv.api_save_note)
    app.router.add_post("/api/transcript/{sid}/summary", srv.api_save_summary)
    app.router.add_get("/api/transcript/{sid}/summary", srv.api_get_summary)
    app.router.add_get("/api/audio/{sid}", srv.api_audio)
    app.router.add_get("/api/shots/{sid}", srv.api_shots)
    app.router.add_get("/api/shot/{sid}/{file}", srv.api_shot_file)
    app.router.add_delete("/api/shot/{sid}/{shot}", srv.api_shot_delete)
    app.router.add_post("/api/shot/{sid}/{shot}/note", srv.api_shot_note)
    app.router.add_post("/api/shot/{sid}", srv.api_shot_add)
    app.router.add_get("/api/search", srv.api_search)
    app.router.add_post("/api/sessions/{sid}/course", srv.api_assign_course)
    app.router.add_post("/api/sessions/{sid}/tags", srv.api_set_tags)
    app.router.add_post("/api/sessions/{sid}/title", srv.api_rename_session)
    app.router.add_get("/api/courses", srv.api_courses)
    app.router.add_post("/api/courses", srv.api_course_create)
    app.router.add_patch("/api/courses/{cid}", srv.api_course_update)
    app.router.add_delete("/api/courses/{cid}", srv.api_course_delete)
    app.router.add_post("/api/share", srv.api_share)
    app.router.add_get("/api/shares", srv.api_share_list)
    app.router.add_post("/api/share/{key}/revoke", srv.api_share_revoke)
    app.router.add_get("/api/shared/{key}", srv.api_shared)
