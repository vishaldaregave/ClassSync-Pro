"""Deepgram Nova-3 Listen v1 transport for ClassSync's mono PCM capture."""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
import logging
import os
from queue import Empty, Full, Queue
import threading
from urllib.parse import urlencode

import aiohttp

from .base import BaseASRProvider
from ..languages import LANGUAGE_CATALOG, provider_language, provider_language_options


BYTES_PER_SECOND = 32000
ENDPOINTS = {
    region: f"wss://api.{region}.deepgram.com/v1/listen"
    for region in ("in", "eu", "au", "us")
}
KEEPALIVE_SECONDS = 3
DRAIN_SECONDS = 10
_LOG = logging.getLogger(__name__)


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
    submitted_chunks: int = 0
    sent_chunks: int = 0
    interim_results: int = 0
    final_results: int = 0
    final_transcript_chars: int = 0
    nonempty_final_results: int = 0
    duplicate_finals_suppressed: int = 0
    queued_events: int = 0
    dropped_events: int = 0
    consumed_events: int = 0
    event_drop_reasons: dict = field(default_factory=dict)
    speech_final_results: int = 0
    utterance_ends: int = 0
    metadata_events: int = 0
    finalize_requests: int = 0
    finalize_acks: int = 0
    close_requests: int = 0
    close_code: int | None = None
    next_submit_log_byte: int = BYTES_PER_SECOND
    next_send_log_byte: int = BYTES_PER_SECOND
    final_signatures: deque = field(default_factory=lambda: deque(maxlen=32))


class DeepgramProvider(BaseASRProvider):
    name = "deepgram"
    has_native_streaming = True
    supported_languages = provider_language_options("deepgram")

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
        profile = provider_language(language, "deepgram")
        lang = profile["language"]
        params = [
            ("model", "nova-3"), ("language", lang), ("encoding", "linear16"),
            ("sample_rate", "16000"), ("channels", "1"),
            ("interim_results", "true"), ("smart_format", "true"),
            ("punctuate", "true"), ("diarize_model", "latest"), ("mip_opt_out", "true"),
            ("endpointing", str(self._endpointing_ms(lang))),
        ]
        if lang == "multi":
            params.extend(("language_hint", hint) for hint in profile["languageHints"])
        terms = self.cfg.get("asr", {}).get("_deepgram_keyterms", ())
        unique = {}
        for value in terms:
            term = " ".join(str(value).split())
            if term and len(term) <= 60:
                unique.setdefault(term.casefold(), term)
        limit = max(0, min(40, int(self.options.get("max_keyterms", 24))))
        params.extend(("keyterm", term) for term in list(unique.values())[:limit])
        return urlencode(params)

    def _endpointing_ms(self, language):
        endpointing = LANGUAGE_CATALOG["endpointing"]
        configured = self.options.get(
            "multilingual_endpointing_ms" if language == "multi" else "endpointing_ms",
            endpointing["multilingualMs"] if language == "multi" else endpointing["defaultMs"],
        )
        return max(100, min(2000, int(configured)))

    def stream_start(self, session_id, language="mixed"):
        if error := self.unavailable():
            raise RuntimeError(error)
        query = self.query(language)
        stream = self.sessions[session_id] = Connection(language)
        region = self.endpoint.split(".")[1] if self.endpoint.startswith("wss://api.") else "unknown"
        _LOG.info(
            "deepgram event=stream_start model=nova-3 region=%s language=%s "
            "encoding=linear16 sample_rate_hz=16000 channels=1 endpointing_ms=%s",
            region, language, self._endpointing_ms(provider_language(language, "deepgram")["language"]),
        )
        threading.Thread(target=self._run, args=(stream, query), daemon=True, name="deepgram").start()

    def _run(self, stream, query):
        try:
            asyncio.run(self._connect(stream, query))
        except Exception as exc:
            # Never emit request URLs, headers, exception text or account information.
            stream.error = stream.error or (
                f"Deepgram streaming connection was interrupted ({type(exc).__name__})."
            )
            _LOG.warning("deepgram event=transport_error error_type=%s", type(exc).__name__)
        finally:
            stream.state = "failed" if stream.error else "closed"
            stream.done.set()
            _LOG.info(
                "deepgram event=stream_closed state=%s close_code=%s submitted_bytes=%d "
                "submitted_seconds=%.3f sent_bytes=%d sent_seconds=%.3f submitted_chunks=%d "
                "sent_chunks=%d interim_results=%d final_results=%d final_transcript_chars=%d "
                "nonempty_final_results=%d duplicate_finals_suppressed=%d queued_events=%d "
                "consumed_events=%d pending_events=%d dropped_events=%d speech_final_results=%d "
                "utterance_ends=%d metadata_events=%d finalize_requests=%d finalize_acks=%d "
                "close_requests=%d error_type=%s",
                stream.state, stream.close_code, stream.submitted,
                stream.submitted / BYTES_PER_SECOND, stream.sent,
                stream.sent / BYTES_PER_SECOND, stream.submitted_chunks, stream.sent_chunks,
                stream.interim_results, stream.final_results, stream.final_transcript_chars,
                stream.nonempty_final_results, stream.duplicate_finals_suppressed,
                stream.queued_events, stream.consumed_events, stream.events.qsize(),
                stream.dropped_events, stream.speech_final_results,
                stream.utterance_ends, stream.metadata_events, stream.finalize_requests,
                stream.finalize_acks, stream.close_requests,
                stream.error.rsplit("(", 1)[-1].rstrip(")") if "(" in stream.error else "",
            )

    async def _connect(self, stream, query):
        async def reject_redirect(*_):
            raise RuntimeError("Regional redirects are disabled")

        trace = aiohttp.TraceConfig()
        trace.on_request_redirect.append(reject_redirect)
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=None, connect=4, sock_connect=4),
            trace_configs=[trace],
        ) as client:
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
                _LOG.warning("deepgram event=handshake_rejected status=%d", exc.status)
                stream.error = cloud_error(exc.status)
                return
            except (aiohttp.ClientError, OSError, TimeoutError) as exc:
                _LOG.warning("deepgram event=connect_failed error_type=%s", type(exc).__name__)
                stream.error = cloud_error(None)
                return
            async with socket:
                stream.state = "connected"
                _LOG.info("deepgram event=connected")
                await self._exchange(socket, stream)

    async def _receive(self, socket, stream):
        async for message in socket:
            if message.type != aiohttp.WSMsgType.TEXT:
                if message.type == aiohttp.WSMsgType.ERROR:
                    _LOG.warning("deepgram event=socket_error close_code=%s", socket.close_code)
                    raise RuntimeError("Listen socket failed")
                continue
            event = json.loads(message.data)
            event_type = event.get("type", "unknown")
            if event.get("from_finalize") is True:
                stream.finalize_acks += 1
                _LOG.info("deepgram event=finalize_ack")
            if event_type == "Error":
                code = str(event.get("code", "")).upper()
                safe_code = "".join(char for char in code if char.isalnum() or char in "_-")[:32]
                _LOG.warning("deepgram event=provider_error code=%s", safe_code or "unspecified")
                stream.error = cloud_error(429 if any(
                    value in code for value in ("QUOTA", "BILLING", "RATE_LIMIT")) else None)
                raise RuntimeError("Listen service error")
            if event_type == "Results":
                alternatives = event.get("channel", {}).get("alternatives") or []
                text = alternatives[0].get("transcript", "") if alternatives else ""
                if not isinstance(text, str):
                    text = ""
                is_final = bool(event.get("is_final"))
                speech_final = bool(event.get("speech_final"))
                stream.final_results += int(is_final)
                if is_final:
                    stream.final_transcript_chars += len(text.strip())
                    stream.nonempty_final_results += int(bool(text.strip()))
                stream.interim_results += int(not is_final)
                stream.speech_final_results += int(speech_final)
                _LOG.info(
                    "deepgram event=result is_final=%s speech_final=%s from_finalize=%s "
                    "start=%.3f duration=%.3f transcript_chars=%d",
                    is_final, speech_final, bool(event.get("from_finalize")),
                    float(event.get("start") or 0), float(event.get("duration") or 0), len(text),
                )
            elif event_type == "UtteranceEnd":
                stream.utterance_ends += 1
                _LOG.info("deepgram event=utterance_end last_word_end=%.3f",
                          float(event.get("last_word_end") or 0))
            elif event_type == "Metadata":
                stream.metadata_events += 1
                _LOG.info("deepgram event=metadata duration=%.3f channels=%s",
                          float(event.get("duration") or 0), event.get("channels", "unknown"))
            else:
                _LOG.debug("deepgram event=provider_event type=%s", str(event_type)[:48])
            if event_type in ("Results", "UtteranceEnd"):
                try:
                    stream.events.put_nowait(event)
                    stream.queued_events += 1
                except Full:
                    stream.dropped_events += 1
                    stream.event_drop_reasons["queue_full"] = (
                        stream.event_drop_reasons.get("queue_full", 0) + 1
                    )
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
                        stream.finalize_requests += 1
                        _LOG.info("deepgram event=finalize_request sent_bytes=%d sent_seconds=%.3f",
                                  stream.sent, stream.sent / BYTES_PER_SECOND)
                        await asyncio.wait_for(socket.send_json({"type": "Finalize"}), 1)
                        stream.close_requests += 1
                        _LOG.info("deepgram event=close_request sent_bytes=%d sent_seconds=%.3f",
                                  stream.sent, stream.sent / BYTES_PER_SECOND)
                        await asyncio.wait_for(socket.send_json({"type": "CloseStream"}), 1)
                        try:
                            await asyncio.wait_for(receiver, DRAIN_SECONDS)
                        except asyncio.TimeoutError as exc:
                            _LOG.warning(
                                "deepgram event=final_drain_timeout timeout_seconds=%d "
                                "final_results=%d finalize_acks=%d close_code=%s",
                                DRAIN_SECONDS, stream.final_results, stream.finalize_acks,
                                socket.close_code,
                            )
                            raise RuntimeError("Deepgram final-result drain timed out.") from exc
                        stream.close_code = socket.close_code
                        if stream.close_code != aiohttp.WSCloseCode.OK:
                            stream.error = cloud_error(None)
                            _LOG.warning(
                                "deepgram event=abnormal_close close_code=%s final_results=%d "
                                "nonempty_final_results=%d metadata_events=%d",
                                stream.close_code, stream.final_results,
                                stream.nonempty_final_results, stream.metadata_events,
                            )
                            raise RuntimeError("Listen socket closed without a normal close frame")
                        _LOG.info(
                            "deepgram event=close_received close_code=%s final_results=%d "
                            "finalize_acks=%d metadata_events=%d",
                            stream.close_code, stream.final_results, stream.finalize_acks,
                            stream.metadata_events,
                        )
                        return
                    if clock() - last_send >= KEEPALIVE_SECONDS:
                        await asyncio.wait_for(socket.send_json({"type": "KeepAlive"}), 1)
                        _LOG.debug("deepgram event=keepalive")
                        last_send = clock()
                    await asyncio.sleep(0.02)
                else:
                    await asyncio.wait_for(socket.send_bytes(pcm), 1)
                    stream.sent += len(pcm)
                    stream.sent_chunks += 1
                    last_send = clock()
                    if stream.sent >= stream.next_send_log_byte:
                        _LOG.debug(
                            "deepgram event=audio_sent bytes=%d seconds=%.3f chunks=%d queue_depth=%d",
                            stream.sent, stream.sent / BYTES_PER_SECOND, stream.sent_chunks,
                            stream.audio.qsize(),
                        )
                        stream.next_send_log_byte = (
                            stream.sent // BYTES_PER_SECOND + 1
                        ) * BYTES_PER_SECOND
        finally:
            if socket.close_code is not None:
                stream.close_code = socket.close_code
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
            stream.submitted_chunks += 1
            if stream.submitted >= stream.next_submit_log_byte:
                _LOG.debug(
                    "deepgram event=audio_queued bytes=%d seconds=%.3f chunks=%d queue_depth=%d",
                    stream.submitted, stream.submitted / BYTES_PER_SECOND,
                    stream.submitted_chunks, stream.audio.qsize(),
                )
                stream.next_submit_log_byte = (
                    stream.submitted // BYTES_PER_SECOND + 1
                ) * BYTES_PER_SECOND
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
                stream.consumed_events += len(events)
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
                stream.duplicate_finals_suppressed += 1
                _LOG.warning("deepgram event=duplicate_final_suppressed start=%.3f duration=%.3f",
                             float(start), float(duration or 0))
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
        texts = []
        for event in events:
            if event.get("type") != "Results" or bool(event.get("is_final")) != final:
                continue
            alternatives = event.get("channel", {}).get("alternatives") or []
            if alternatives:
                text = alternatives[0].get("transcript", "")
                if isinstance(text, str):
                    texts.append(text)
        return texts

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
        if not stream.done.wait(DRAIN_SECONDS + 2):
            stream.error = stream.error or "Deepgram did not finish within the drain timeout."
            stream.abort.set()

    def status(self, session_id):
        stream = self.sessions.get(session_id)
        if stream is None:
            return {"state": "closed", "error": ""}
        return {
            "state": stream.state,
            "error": stream.error,
            "submitted_bytes": stream.submitted,
            "sent_bytes": stream.sent,
            "submitted_chunks": stream.submitted_chunks,
            "sent_chunks": stream.sent_chunks,
            "interim_results": stream.interim_results,
            "final_results": stream.final_results,
            "final_transcript_chars": stream.final_transcript_chars,
            "nonempty_final_results": stream.nonempty_final_results,
            "duplicate_finals_suppressed": stream.duplicate_finals_suppressed,
            "queued_events": stream.queued_events,
            "dropped_events": stream.dropped_events,
            "consumed_events": stream.consumed_events,
            "event_drop_reasons": dict(stream.event_drop_reasons),
            "speech_final_results": stream.speech_final_results,
            "utterance_ends": stream.utterance_ends,
            "metadata_events": stream.metadata_events,
            "finalize_requests": stream.finalize_requests,
            "finalize_acks": stream.finalize_acks,
            "close_requests": stream.close_requests,
            "close_code": stream.close_code,
        }

    def close(self, session_id):
        if stream := self.sessions.pop(session_id, None):
            stream.abort.set()
        self._last_events.pop(session_id, None)
