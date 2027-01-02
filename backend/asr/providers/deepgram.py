"""Deepgram Nova-3 Listen v1 transport for ClassSync's mono PCM capture."""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
import os
from queue import Empty, Full, Queue
import threading
from urllib.parse import urlencode

import aiohttp

from .base import BaseASRProvider


BYTES_PER_SECOND = 32000
ENDPOINTS = {
    region: f"wss://api.{region}.deepgram.com/v1/listen"
    for region in ("in", "eu", "au", "us")
}
LANGUAGES = {"en": "en-IN", "en-IN": "en-IN", "hi": "hi", "mr": "mr"}
KEEPALIVE_SECONDS = 3
DRAIN_SECONDS = 4


def cloud_error(status):
    if status in (401, 403):
        return "Deepgram credentials or regional access were rejected."
    if status in (402, 429):
        return "Deepgram quota, billing or rate limit was reached."
    if status == 400:
        return "Deepgram rejected the Nova-3 streaming configuration."
    return "Deepgram connection is unavailable."


@dataclass
class Connection:
    language: str
    audio: Queue = field(default_factory=lambda: Queue(maxsize=128))
    events: Queue = field(default_factory=lambda: Queue(maxsize=256))
    closing: threading.Event = field(default_factory=threading.Event)
    abort: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    state: str = "connecting"
    error: str = ""
    submitted: int = 0
    sent: int = 0
    final_signatures: deque = field(default_factory=lambda: deque(maxlen=32))


class DeepgramProvider(BaseASRProvider):
    name = "deepgram"
    has_native_streaming = True
    supported_languages = [
        {"code": "en-IN", "name": "English (India)"},
        {"code": "hi", "name": "Hindi"},
        {"code": "mr", "name": "Marathi"},
        {"code": "classroom", "name": "Mixed English, Hindi and Marathi"},
    ]

    def __init__(self, cfg=None):
        super().__init__(cfg)
        asr = self.cfg.get("asr", {})
        self.options = asr.get("deepgram") or {}
        self.authorized = asr.get("_deepgram_authorized") is True
        self.endpoint = self.options.get("endpoint", ENDPOINTS["in"])
        max_audio_seconds = max(0, min(5400, int(self.options.get("max_audio_seconds", 5400))))
        self.max_bytes = max_audio_seconds * BYTES_PER_SECOND
        self.api_key = os.environ.get("DEEPGRAM_API_KEY", "").strip()
        self.sessions = {}
        self._last_events = {}

    def unavailable(self):
        if not self.authorized:
            return "Cloud transcription was not authorized for this recording."
        if self.options.get("enabled") is not True:
            return "Deepgram is disabled by the server administrator."
        if not self.api_key:
            return "Deepgram credentials are missing on the server."
        if self.endpoint not in ENDPOINTS.values():
            return "The server did not configure a supported Deepgram regional endpoint."
        privacy = self.cfg.get("privacy", {})
        region = str(privacy.get("data_residency_region", "in")).lower()
        if privacy.get("allow_cross_border") is not True and self.endpoint != ENDPOINTS.get(region):
            return "The Deepgram endpoint conflicts with the server data residency policy."
        if self.max_bytes <= 0:
            return "The server has disabled Deepgram audio usage."
        return ""

    def query(self, language):
        lang = LANGUAGES.get(language, "multi")
        params = [
            ("model", "nova-3"), ("language", lang), ("encoding", "linear16"),
            ("sample_rate", "16000"), ("channels", "1"),
            ("interim_results", "true"), ("smart_format", "true"),
            ("punctuate", "true"), ("diarize_model", "latest"), ("mip_opt_out", "true"),
            ("endpointing", str(max(100, min(2000, int(self.options.get("endpointing_ms", 450)))))),
        ]
        if lang == "multi":
            params.extend(("language_hint", hint) for hint in ("en", "hi", "mr"))
        terms = self.cfg.get("asr", {}).get("_deepgram_keyterms", ())
        unique = {}
        for value in terms:
            term = " ".join(str(value).split())
            if term and len(term) <= 60:
                unique.setdefault(term.casefold(), term)
        limit = max(0, min(40, int(self.options.get("max_keyterms", 24))))
        params.extend(("keyterm", term) for term in list(unique.values())[:limit])
        return urlencode(params)

    def stream_start(self, session_id, language="classroom"):
        if error := self.unavailable():
            raise RuntimeError(error)
        query = self.query(language)
        stream = self.sessions[session_id] = Connection(language)
        threading.Thread(target=self._run, args=(stream, query), daemon=True, name="deepgram").start()

    def _run(self, stream, query):
        try:
            asyncio.run(self._connect(stream, query))
        except Exception:
            # Never emit request URLs, headers, exception text or account information.
            stream.error = stream.error or "Deepgram streaming connection was interrupted."
        finally:
            stream.state = "failed" if stream.error else "closed"
            stream.done.set()

    async def _connect(self, stream, query):
        async def reject_redirect(*_):
            raise RuntimeError("Regional redirects are disabled")

        trace = aiohttp.TraceConfig()
        trace.on_request_redirect.append(reject_redirect)
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=None, connect=4, sock_connect=4),
            trace_configs=[trace],
        ) as client:
            for attempt in range(3):
                if stream.abort.is_set() or stream.closing.is_set() and stream.audio.empty():
                    return
                try:
                    async with asyncio.timeout(4):
                        socket = await client.ws_connect(
                            f"{self.endpoint}?{query}",
                            headers={"Authorization": f"Token {self.api_key}"},
                            max_msg_size=1024 * 1024,
                        )
                except aiohttp.WSServerHandshakeError as exc:
                    if exc.status < 500:
                        stream.error = cloud_error(exc.status)
                        return
                except (aiohttp.ClientError, OSError, TimeoutError):
                    pass
                else:
                    async with socket:
                        stream.state = "connected"
                        await self._exchange(socket, stream)
                    return  # Never resend audio to Deepgram after a connected stream.
                if attempt < 2:
                    await asyncio.sleep(0.25 * 2 ** attempt)
            stream.error = cloud_error(None)

    async def _receive(self, socket, stream):
        async for message in socket:
            if message.type != aiohttp.WSMsgType.TEXT:
                if message.type == aiohttp.WSMsgType.ERROR:
                    raise RuntimeError("Listen socket failed")
                continue
            event = json.loads(message.data)
            if event.get("type") == "Error":
                code = str(event.get("code", "")).upper()
                stream.error = cloud_error(429 if any(
                    value in code for value in ("QUOTA", "BILLING", "RATE_LIMIT")) else None)
                raise RuntimeError("Listen service error")
            if event.get("type") in ("Results", "UtteranceEnd"):
                try:
                    stream.events.put_nowait(event)
                except Full:
                    stream.error = "Deepgram result queue is full; transcription stopped."
                    stream.abort.set()
                    return

    async def _exchange(self, socket, stream):
        clock = asyncio.get_running_loop().time
        last_send = clock()
        receiver = asyncio.create_task(self._receive(socket, stream))
        try:
            while not stream.abort.is_set():
                if receiver.done():
                    await receiver
                    raise RuntimeError("Unexpected Listen close")
                try:
                    pcm = stream.audio.get_nowait()
                except Empty:
                    if stream.closing.is_set():
                        await asyncio.wait_for(socket.send_json({"type": "CloseStream"}), 1)
                        async with asyncio.timeout(DRAIN_SECONDS - 1):
                            await receiver
                        if socket.close_code != 1000:
                            raise RuntimeError("Listen finalization did not close cleanly")
                        return
                    if clock() - last_send >= KEEPALIVE_SECONDS:
                        await asyncio.wait_for(socket.send_json({"type": "KeepAlive"}), 1)
                        last_send = clock()
                    await asyncio.sleep(0.02)
                else:
                    await asyncio.wait_for(socket.send_bytes(pcm), 1)
                    stream.sent += len(pcm)
                    last_send = clock()
        finally:
            if not receiver.done():
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)

    def enqueue_audio(self, session_id, pcm):
        stream = self.sessions[session_id]
        if stream.abort.is_set() or stream.done.is_set() or stream.closing.is_set() or not pcm:
            return
        if len(pcm) > BYTES_PER_SECOND or len(pcm) % 2:
            raise ValueError("Expected bounded mono PCM16 audio")
        if stream.submitted + len(pcm) > self.max_bytes:
            stream.error = "Deepgram audio usage limit reached."
            stream.abort.set()
            return
        try:
            stream.audio.put_nowait(pcm)
            stream.submitted += len(pcm)
        except Full:
            stream.error = "Deepgram could not keep up with the audio stream."
            stream.abort.set()

    def take_events(self, session_id):
        stream = self.sessions[session_id]
        events = []
        while True:
            try:
                events.append(stream.events.get_nowait())
            except Empty:
                return events

    @staticmethod
    def _unique_events(stream, events):
        unique = []
        for event in events:
            if event.get("type") != "Results" or not event.get("is_final"):
                unique.append(event)
                continue
            alternatives = event.get("channel", {}).get("alternatives") or []
            text = alternatives[0].get("transcript", "").strip() if alternatives else ""
            start = event.get("start")
            duration = event.get("duration")
            if not text or not isinstance(start, (int, float)):
                unique.append(event)
                continue
            signature = (round(start, 2), round(duration, 2) if isinstance(duration, (int, float)) else None,
                         text.casefold())
            if signature in stream.final_signatures:
                continue
            stream.final_signatures.append(signature)
            unique.append(event)
        return unique

    def feed_pcm16k(self, session_id, pcm_bytes):
        self.enqueue_audio(session_id, pcm_bytes)
        stream = self.sessions[session_id]
        events = self._unique_events(stream, self.take_events(session_id))
        self._last_events[session_id] = events
        return self._texts(events, False), self._texts(events, True)

    def take_last_events(self, session_id):
        return self._last_events.pop(session_id, [])

    @staticmethod
    def _texts(events, final):
        return [event["channel"]["alternatives"][0]["transcript"] for event in events
                if event.get("type") == "Results" and bool(event.get("is_final")) == final
                and event.get("channel", {}).get("alternatives")]

    @staticmethod
    def result_metadata(events):
        words = []
        languages = []
        speakers = set()
        for event in events:
            if event.get("type") != "Results" or not event.get("is_final"):
                continue
            alternatives = event.get("channel", {}).get("alternatives") or []
            if not alternatives:
                continue
            alternative = alternatives[0]
            language = alternative.get("languages") or alternative.get("language") or event.get("language")
            if language:
                languages.extend(language if isinstance(language, list) else [language])
            for word in alternative.get("words") or []:
                entry = {key: word[key] for key in ("word", "start", "end", "confidence", "speaker")
                         if key in word}
                if "speaker" in entry:
                    speakers.add(entry["speaker"])
                if entry:
                    words.append(entry)
        metadata = {"asr_provider": "deepgram"}
        if languages:
            metadata["asr_language"] = list(dict.fromkeys(languages))
        if words:
            metadata["asr_words"] = words
        if speakers:
            metadata["asr_speakers"] = sorted(speakers)
        return metadata

    def partials(self, session_id):
        # The rich event consumer drains interim and final events together.
        return []

    def finals(self, session_id):
        if session_id not in self.sessions:
            return []
        events = self._unique_events(self.sessions[session_id], self.take_events(session_id))
        self._last_events[session_id] = events
        return self._texts(events, True)

    def language(self, session_id):
        return self.sessions[session_id].language

    def finish(self, session_id):
        stream = self.sessions[session_id]
        stream.closing.set()
        if not stream.done.wait(DRAIN_SECONDS):
            stream.error = stream.error or "Deepgram did not finish within the drain timeout."
            stream.abort.set()

    def status(self, session_id):
        stream = self.sessions.get(session_id)
        if stream is None:
            return {"state": "closed", "error": ""}
        return {"state": stream.state, "error": stream.error}

    def close(self, session_id):
        if stream := self.sessions.pop(session_id, None):
            stream.abort.set()
        self._last_events.pop(session_id, None)
