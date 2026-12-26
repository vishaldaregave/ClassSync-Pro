# -*- coding: utf-8 -*-
"""Authentication and Account Management router."""
from aiohttp import web


def register_routes(app: web.Application, srv) -> None:
    """Register auth and account management routes."""
    app.router.add_post("/api/register/code", srv.api_register_code)
    app.router.add_post("/api/register", srv.api_register)
    app.router.add_post("/api/login", srv.api_login)
    app.router.add_get("/api/me", srv.api_me)
    app.router.add_post("/api/logout", srv.api_logout)
    app.router.add_post("/api/account/delete", srv.api_account_delete)
