import asyncio
import os
import secrets
import sys
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.normpath(os.path.join(HERE, ".."))
SERVICE_DIR = os.path.normpath(os.path.join(BACKEND_DIR, "service"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from service.server import App
import voiceprint


def test_voiceprint_enrollment_requires_explicit_consent(tmp_path, monkeypatch):
    async def run():
        app = App()
        app.token = "test-owner-token"
        app.accounts.records_dir = str(tmp_path)
        app._records_root = lambda: str(tmp_path)
        email = f"voiceprint-admin-{secrets.token_hex(4)}@example.test"
        token, _ = app.accounts.register(email, "Admin", "Passw0rd123!", role="admin")
        expected_key = app._user_key_for_token(token)
        client = TestClient(TestServer(app.build()))
        await client.start_server()
        try:
            monkeypatch.setattr(
                "privacy.consent.has_consent", lambda _key, _purpose: False)
            with patch.object(voiceprint, "upsert_voice") as upsert:
                denied = await client.post(
                    "/api/voiceprints",
                    headers={"X-Token": token},
                    json={"name": "Consenting volunteer", "embedding": [1.0] * 8},
                )
                assert denied.status == 403
                assert "consent" in (await denied.json())["error"].lower()
                upsert.assert_not_called()

            monkeypatch.setattr(
                "privacy.consent.has_consent", lambda key, purpose: (
                    key == expected_key and purpose == "voiceprint"))
            with patch.object(voiceprint, "upsert_voice", return_value="v1") as upsert:
                allowed = await client.post(
                    "/api/voiceprints",
                    headers={"X-Token": token},
                    json={"name": "Consenting volunteer", "embedding": [1.0] * 8},
                )
                assert allowed.status == 200
                assert (await allowed.json())["id"] == "v1"
                upsert.assert_called_once()
                assert upsert.call_args.kwargs["key"] == expected_key
        finally:
            await client.close()

    asyncio.run(run())
