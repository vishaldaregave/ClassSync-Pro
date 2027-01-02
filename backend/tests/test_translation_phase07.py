# -*- coding: utf-8 -*-
import asyncio
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from backend.service import meeting
from backend.service.server import App, Session, resolve_translation_pair
from translation import languages
from translation.adapter import AlreadyInTargetLanguage, TranslationAdapter


def _queued_session(directory, translator, *, capacity=16, timeout=0.2):
    session = Session.__new__(Session)
    session.rec = SimpleNamespace(dir=str(directory))
    session.translator = translator
    session.wu_translator = None
    session.translate_wu = False
    session.translate_pool = ThreadPoolExecutor(max_workers=1)
    session._translation_closed = threading.Event()
    session._translation_future_lock = threading.Lock()
    session._translation_futures = set()
    session._translation_future_ids = {}
    session._translation_scheduled = set()
    session._translation_capacity = threading.BoundedSemaphore(capacity)
    session._translation_drain_timeout_s = timeout
    session._trans_lock = threading.Lock()
    session.emit = lambda message: None
    return session


def _wait_for(predicate, timeout=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def test_translation_catalog_is_shared_and_rejects_unvalidated_languages():
    catalog_path = os.path.join(os.path.dirname(__file__), "..", "..", "shared", "translation_languages.json")
    with open(catalog_path, encoding="utf-8") as handle:
        catalog = json.load(handle)
    assert {code for code, item in languages.LANGUAGES.items() if item["validated"]} == {"en", "hi", "mr"}
    assert catalog["defaultSource"] == "en" and catalog["defaultTarget"] == "hi"
    assert languages.MIXED_SOURCE == "auto"
    for client in ("frontend", "mobile"):
        client_catalog = os.path.join(os.path.dirname(__file__), "..", "..", client, "src", "lib", "translateLangs.ts")
        with open(client_catalog, encoding="utf-8") as handle:
            assert "../../../shared/translation_languages.json" in handle.read()
    mobile_record = os.path.join(os.path.dirname(__file__), "..", "..", "mobile", "src", "pages", "record", "page.tsx")
    with open(mobile_record, encoding="utf-8") as handle:
        assert "DEFAULT_TRANSLATION_SOURCE" in handle.read()
    with open(mobile_record, encoding="utf-8") as handle:
        assert "DEFAULT_TRANSLATION_TARGET" in handle.read()
    assert resolve_translation_pair({"translate_from": "auto", "translate_to": "mr"}) == ("auto", "mr")
    assert resolve_translation_pair({"translate_from": "en", "translate_to": "en"}) == ("en", "en")
    for pair in (("zh", "en"), ("en", "zh"), ("hi-Latn", "mr")):
        with pytest.raises(languages.TranslationLanguageError):
            resolve_translation_pair({"translate_from": pair[0], "translate_to": pair[1]})


def test_local_translation_adapter_requires_loopback_and_strict_response(monkeypatch):
    calls = []
    response = {"status": "translated", "text": "नमूना अनुवाद"}

    class FakeLocalLLM:
        provider, is_local, ready = "ollama", True, True
        timeout = 50

        def __init__(self, _cfg):
            pass

        def chat(self, *args, **kwargs):
            calls.append((args, kwargs))
            return response

    monkeypatch.setattr("translation.adapter.LLMClient", FakeLocalLLM)
    adapter = TranslationAdapter({"translation": {"timeout_s": 10}})
    assert adapter.translate_text("A sample sentence.", "en", "hi") == "नमूना अनुवाद"
    assert calls[0][1]["retries"] == 0 and calls[0][1]["temperature"] == 0
    assert calls[0][1]["json_object"] is True
    response.update(status="already_target", text="यह मान शून्य है।")
    with pytest.raises(AlreadyInTargetLanguage):
        adapter.translate_text("यह मान शून्य है।", "auto", "hi")
    response.update(status="translated", text="नमूना अनुवाद")

    monkeypatch.setattr("translation.adapter.LLMClient", lambda _cfg: SimpleNamespace(
        provider="openai", is_local=False, ready=True, timeout=10,
        chat=lambda *args, **kwargs: pytest.fail("Cloud LLM must not be called"),
    ))
    with pytest.raises(PermissionError, match="loopback Ollama"):
        TranslationAdapter().translate_text("Hello.", "en", "hi")
    with pytest.raises(languages.TranslationLanguageError):
        adapter.translate_text("Hello.", "en", "zh")


def test_translation_adapter_surfaces_local_timeout_without_retry(monkeypatch):
    calls = []

    class SlowLocalLLM:
        provider, is_local, ready = "ollama", True, True
        timeout = 50

        def __init__(self, _cfg):
            pass

        def chat(self, *args, **kwargs):
            calls.append(kwargs.get("retries"))
            raise TimeoutError("local model request timed out")

    monkeypatch.setattr("translation.adapter.LLMClient", SlowLocalLLM)
    adapter = TranslationAdapter()
    with pytest.raises(TimeoutError, match="timed out"):
        adapter.translate_text("Hello.", "en", "hi")
    assert calls == [0]


def test_caption_translation_queue_orders_and_deduplicates(tmp_path):
    calls, messages = [], []
    translated = threading.Event()

    class Translator:
        def translate_text(self, text, source, target):
            calls.append((text, source, target))
            return f"translated: {text}"

    session = _queued_session(tmp_path, Translator())
    session.emit = lambda message: (messages.append(message),
                                    translated.set() if message["type"] == "line_translation" and
                                    message["id"] == 2 else None)
    try:
        session._schedule_translation(1, "First line", "en", "hi")
        session._schedule_translation(1, "First line", "en", "hi")
        session._schedule_translation(2, "Second line", "en", "mr")
        assert translated.wait(2)
        assert calls == [("First line", "en", "hi"), ("Second line", "en", "mr")]
        with open(tmp_path / "translations.json", encoding="utf-8") as handle:
            assert json.load(handle) == {"1": "translated: First line", "2": "translated: Second line"}
        assert [item["id"] for item in messages if item["type"] == "line_translation"] == [1, 2]
    finally:
        session.translate_pool.shutdown(wait=True)


def test_translation_queue_backpressure_and_stop_cancellation(tmp_path):
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()

    class SlowTranslator:
        def translate_text(self, text, source, target):
            entered.set()
            release.wait(2)
            finished.set()
            return "translated"

    messages = []
    session = _queued_session(tmp_path, SlowTranslator(), capacity=1, timeout=0.01)
    session.emit = messages.append
    session._schedule_translation(1, "first", "en", "hi")
    assert entered.wait(1)
    session._schedule_translation(2, "second", "en", "hi")
    assert _wait_for(lambda: any(
        item.get("id") == 2 and item.get("status") == "failed" for item in messages
    ))
    session._drain_translation_pool()
    assert any(item.get("id") == 1 and item.get("status") == "cancelled" for item in messages)
    release.set()
    assert finished.wait(1)
    assert not any(item["type"] == "line_translation" for item in messages)


def test_translation_queue_drains_and_isolates_equal_caption_ids(tmp_path):
    first_dir, second_dir = tmp_path / "first", tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    first_started, first_release, first_done = threading.Event(), threading.Event(), threading.Event()

    class Translator:
        def __init__(self, output):
            self.output = output

        def translate_text(self, text, source, target):
            if self.output == "first translation":
                first_started.set()
                first_release.wait(1)
                first_done.set()
            return self.output

    first = _queued_session(first_dir, Translator("first translation"), timeout=1)
    second = _queued_session(second_dir, Translator("second translation"))
    try:
        first._schedule_translation(1, "same source", "en", "hi")
        second._schedule_translation(1, "same source", "en", "mr")
        assert first_started.wait(1)
        assert _wait_for(lambda: os.path.exists(second_dir / "translations.json"))
        first_release.set()
        first._drain_translation_pool()
        assert first_done.is_set()
        with open(first_dir / "translations.json", encoding="utf-8") as handle:
            assert json.load(handle) == {"1": "first translation"}
        with open(second_dir / "translations.json", encoding="utf-8") as handle:
            assert json.load(handle) == {"1": "second translation"}
    finally:
        first_release.set()
        first.translate_pool.shutdown(wait=True)
        second.translate_pool.shutdown(wait=True)


def test_translation_persistence_failure_is_reported(tmp_path, monkeypatch):
    from backend.service import server as server_module

    session = _queued_session(tmp_path, SimpleNamespace(
        translate_text=lambda *args: "translated"
    ))
    messages = []
    session.emit = messages.append
    monkeypatch.setattr(server_module, "_persist_translation_to_dir",
                        lambda *args: (_ for _ in ()).throw(OSError("disk is read-only")))
    try:
        session._schedule_translation(9, "source", "en", "hi")
        assert _wait_for(lambda: any(
            item.get("id") == 9 and item.get("status") == "failed" for item in messages
        ))
        assert any("Could not persist translation" in item.get("error", "") for item in messages)
    finally:
        session.translate_pool.shutdown(wait=True)


def test_saved_translations_and_unfinished_status_restore(tmp_path, monkeypatch):
    session_dir = tmp_path / "saved"
    session_dir.mkdir()
    (session_dir / "transcript.jsonl").write_text(
        '{"id":1,"text":"Original one","ts":"00:01"}\n{"id":2,"text":"Original two","ts":"00:02"}\n',
        encoding="utf-8",
    )
    (session_dir / "translations.json").write_text('{"1":"अनुवाद"}', encoding="utf-8")
    (session_dir / "translation_status.json").write_text(
        '{"2":{"status":"cancelled","error":"retry is available"}}', encoding="utf-8"
    )
    app = App.__new__(App)
    monkeypatch.setattr(app, "_session_dir", lambda _sid: str(session_dir))
    _, lines = app._load_lines("saved")
    assert [(line["text"], line.get("translation_status")) for line in lines] == [
        ("Original one", "ready"), ("Original two", "cancelled")
    ]
    assert lines[0]["translation"] == "अनुवाद"
    assert lines[1]["translation_error"] == "retry is available"


@pytest.mark.asyncio
async def test_translation_retry_is_owner_scoped_deduplicated_and_persisted(tmp_path, monkeypatch):
    import translation as translation_package

    entered, release = threading.Event(), threading.Event()
    calls = []

    class Adapter:
        def __init__(self, _cfg):
            pass

        def translate_text(self, text, source, target):
            calls.append((text, source, target))
            entered.set()
            release.wait(2)
            return "saved translation"

    monkeypatch.setattr(translation_package, "TranslationAdapter", Adapter)
    directory = tmp_path / "session"
    directory.mkdir()
    (directory / "meta.json").write_text('{"translate_from":"en","translate_to":"hi"}', encoding="utf-8")
    app = App.__new__(App)
    app.cfg = {}
    app._translation_retry_slots = asyncio.Semaphore(1)
    app._translation_retry_inflight = set()
    app.check_token = lambda _request: True
    app._owns_session = lambda _request, _sid: True
    def load_lines(_sid):
        line = {"id": 1, "text": "Original caption"}
        translations_path = directory / "translations.json"
        if translations_path.exists():
            line["translation"] = json.loads(translations_path.read_text(encoding="utf-8")).get("1")
        return None, [line]

    app._load_lines = load_lines
    app._session_dir = lambda _sid: str(directory)
    web_app = web.Application()
    web_app.router.add_post(
        "/api/transcript/{sid}/translation/{line_id:\\d+}/retry",
        app.api_retry_translation,
    )
    async with TestClient(TestServer(web_app)) as client:
        first = asyncio.create_task(client.post("/api/transcript/session/translation/1/retry"))
        assert await asyncio.get_running_loop().run_in_executor(None, entered.wait, 1)
        duplicate = await client.post("/api/transcript/session/translation/1/retry")
        assert duplicate.status == 409
        release.set()
        response = await first
        assert response.status == 200
        assert (await response.json())["translated_text"] == "saved translation"
        repeated = await client.post("/api/transcript/session/translation/1/retry")
        assert repeated.status == 200 and (await repeated.json())["translated_text"] == "saved translation"
    assert calls == [("Original caption", "en", "hi")]
    with open(directory / "translations.json", encoding="utf-8") as handle:
        assert json.load(handle) == {"1": "saved translation"}


@pytest.mark.asyncio
async def test_translation_retry_persists_already_target_and_failed_states(tmp_path, monkeypatch):
    import translation as translation_package

    mode = {"value": "already"}

    class Adapter:
        def __init__(self, _cfg):
            pass

        def translate_text(self, text, source, target):
            if mode["value"] == "already":
                raise AlreadyInTargetLanguage("already target")
            raise ValueError("model returned invalid output")

    monkeypatch.setattr(translation_package, "TranslationAdapter", Adapter)
    directory = tmp_path / "session"
    directory.mkdir()
    (directory / "meta.json").write_text('{"translate_from":"en","translate_to":"hi"}', encoding="utf-8")
    (directory / "transcript.jsonl").write_text(
        '{"id":1,"text":"Original caption"}\n', encoding="utf-8"
    )
    app = App.__new__(App)
    app.cfg = {}
    app._translation_retry_slots = asyncio.Semaphore(1)
    app._translation_retry_inflight = set()
    app.check_token = lambda _request: True
    app._owns_session = lambda _request, _sid: True
    app._session_dir = lambda _sid: str(directory)
    web_app = web.Application()
    web_app.router.add_post(
        "/api/transcript/{sid}/translation/{line_id:\\d+}/retry",
        app.api_retry_translation,
    )
    async with TestClient(TestServer(web_app)) as client:
        already = await client.post("/api/transcript/session/translation/1/retry")
        assert already.status == 200 and (await already.json())["status"] == "already_target"
        _, lines = App._load_lines(app, "session")
        assert lines[0]["translation_status"] == "not_needed"

        mode["value"] = "failed"
        failed = await client.post("/api/transcript/session/translation/1/retry")
        assert failed.status == 502
        _, lines = App._load_lines(app, "session")
        assert lines[0]["translation_status"] == "failed"
        assert lines[0]["translation_error"] == "model returned invalid output"


@pytest.mark.asyncio
async def test_meeting_translator_requires_auth_consent_and_stops_after_revocation(monkeypatch):
    consent = {"active": False}
    engines = []

    class Engine:
        def __init__(self, langs, **kwargs):
            self.langs, self.pushes, self.closed = langs, 0, False
            engines.append(self)

        def push(self, _audio):
            self.pushes += 1

        def close(self):
            self.closed = True

    monkeypatch.setattr(meeting, "MultiTranslator", Engine)
    app = web.Application()
    async def meeting_handler(request):
        return await meeting.meeting_ws(
            request,
            check_token=lambda req: req.headers.get("X-Token") == "valid",
            user_key="student",
            has_cloud_consent=lambda: consent["active"],
        )

    async def anonymous_handler(request):
        return await meeting.meeting_ws(
            request, check_token=lambda req: req.headers.get("X-Token") == "valid",
            user_key=None, has_cloud_consent=lambda: True,
        )

    app.router.add_get("/meeting", meeting_handler)
    app.router.add_get("/anonymous", anonymous_handler)
    async with TestClient(TestServer(app)) as client:
        unauthorized = await client.get("/meeting")
        assert unauthorized.status == 401
        anonymous = await client.get("/anonymous", headers={"X-Token": "valid"})
        assert anonymous.status == 401
        ws = await client.ws_connect("/meeting", headers={"X-Token": "valid"})
        await ws.send_json({"cmd": "start", "langs": ["en"], "cloud_authorized": False})
        assert "Authorize" in (await ws.receive_json())["msg"]
        await ws.send_json({"cmd": "start", "langs": ["unsupported"], "cloud_authorized": True})
        assert "consent" in (await ws.receive_json())["msg"].lower()
        consent["active"] = True
        await ws.send_json({"cmd": "start", "langs": ["unsupported"], "cloud_authorized": True})
        assert "unsupported" in (await ws.receive_json())["msg"].lower()
        await ws.send_json({"cmd": "start", "langs": ["en"], "cloud_authorized": True})
        assert (await ws.receive_json())["type"] == "started"
        await ws.send_bytes(b"\x01\x00")
        for _ in range(100):
            if engines and engines[0].pushes == 1:
                break
            await asyncio.sleep(0.01)
        assert engines and engines[0].pushes == 1
        consent["active"] = False
        await ws.send_bytes(b"\x02\x00")
        events = [await ws.receive_json(), await ws.receive_json()]
        assert [event["type"] for event in events] == ["error", "stopped"]
        assert engines[0].pushes == 1 and engines[0].closed
        await ws.close()
