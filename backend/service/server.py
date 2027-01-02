# -*- coding: utf-8 -*-
r"""Real-time classroom subtitle service.

One process does three things:
  1. HTTPS-hosts the Word add-in web page (task pane)
  2. WebSockets recognition results to Word in real time
  3. Capture -> VAD segmentation -> speaker -> recognition -> highlighting -> disk

Even if Word isn't connected, recording and transcription keep running and
keep saving to disk -- no more "the plugin died and the whole class was wasted".

Start:  ..\scripts\start.ps1
"""
import asyncio
import hashlib
import json
import os
import re
import secrets
import ssl
import sys
import tempfile
import threading
import unicodedata

if sys.stdout is None:
    try:
        sys.stdout = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.log'), 'a', encoding='utf-8')
    except Exception:
        sys.stdout = open(os.devnull, 'w')
if sys.stderr is None:
    try:
        sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server_err.log'), 'a', encoding='utf-8')
    except Exception:
        sys.stderr = open(os.devnull, 'w')
import time
import traceback
import weakref
from concurrent.futures import ThreadPoolExecutor, wait

import numpy as np
from aiohttp import web, WSMsgType, WSCloseCode

sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env_config import apply_environment, load_environment

load_environment()

import audio as audio_mod
from vad import Segmenter
from asr import ASRWorker
from asr.languages import DEFAULT_ASR_LANGUAGE, FOLLOW_TRANSLATION_SOURCE, resolve_asr_language
from speaker import SpeakerID, VOICEPRINT_THRESHOLD
from highlight import Highlighter, rematch_spans
import greek
from recorder import Recorder
try:
    from word_com import WordWriter          # only present on Windows + Word
except Exception:                             # absent on Linux servers, so disable the write-to-Word path
    WordWriter = None
# word_com is importable on Mac/Linux (the Windows-only code lives inside methods, via ctypes.windll),
# so the try above can't disable it. Always disable on non-Windows, or enabling "write to Word" crashes the thread and hangs startup.
if sys.platform != "win32":
    WordWriter = None
from summarize import DeepSeek, summary_language
from translation.languages import (
    MIXED_SOURCE,
    TranslationLanguageError,
    validate_translation_pair,
)
from library import Library
from accounts import Accounts
import recordings_db
import netcert

HERE = os.path.dirname(os.path.abspath(__file__))
ADDIN_DIR = os.path.normpath(os.path.join(HERE, "..", "addin"))
WEBAPP_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "frontend", "out"))
TOKEN_FILE = os.path.join(HERE, "token.txt")
_TRANSLATION_LOCKS_GUARD = threading.Lock()
_TRANSLATION_LOCKS = {}


def _translation_store_lock(directory):
    key = os.path.normcase(os.path.abspath(directory))
    with _TRANSLATION_LOCKS_GUARD:
        return _TRANSLATION_LOCKS.setdefault(key, threading.Lock())


def _atomic_json_write(path, data):
    temporary_path = path + ".part"
    with open(temporary_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(temporary_path, path)


def _persist_translation_to_dir(directory, line_id, translated):
    with _translation_store_lock(directory):
        path = os.path.join(directory, "translations.json")
        translations = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                translations = json.load(handle)
        if translations.get(str(line_id)) == translated:
            return False
        translations[str(line_id)] = translated
        _atomic_json_write(path, translations)

        status_path = os.path.join(directory, "translation_status.json")
        if os.path.exists(status_path):
            with open(status_path, encoding="utf-8") as handle:
                statuses = json.load(handle)
            statuses.pop(str(line_id), None)
            _atomic_json_write(status_path, statuses)
        return True


def _persist_translation_status_to_dir(directory, line_id, status, error="", lock=None):
    store_lock = lock or _translation_store_lock(directory)
    path = os.path.join(directory, "translation_status.json")
    with store_lock:
        states = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                states = json.load(handle)
        if status == "ready":
            states.pop(str(line_id), None)
        else:
            state = {"status": status}
            if error:
                state["error"] = error
            states[str(line_id)] = state
        _atomic_json_write(path, states)


def load_config():
    p = os.path.join(HERE, "config.json")
    if not os.path.exists(p):
        p = os.path.join(HERE, "config.example.json")
    with open(p, encoding="utf-8") as f:
        return apply_environment(json.load(f))


def resolve_automatic_backend(cfg, cloud_authorized, account_consent):
    asr_cfg = cfg["asr"]
    asr_cfg["_deepgram_authorized"] = False
    if not cloud_authorized:
        return "whisper", False, (
            "Automatic mode is offline because cloud processing was not authorized for this recording."
        )
    if not account_consent:
        return "whisper", False, (
            "Automatic mode is offline because external cloud-processing consent is missing."
        )
    asr_cfg["_deepgram_authorized"] = True
    from asr.providers.deepgram import DeepgramProvider
    unavailable = DeepgramProvider(cfg).unavailable()
    if unavailable:
        asr_cfg["_deepgram_authorized"] = False
        return "whisper", False, f"Automatic mode is offline: {unavailable}"
    return "deepgram", True, ""


def _parse_hotwords(value):
    """Keep comma/newline-delimited phrases intact while accepting legacy space lists."""
    if isinstance(value, str):
        parts = (re.split(r"[,;\r\n]+", value) if re.search(r"[,;\r\n]", value)
                 else value.split())
    elif isinstance(value, (list, tuple)):
        parts = value
    else:
        return []
    result, seen = [], set()
    for item in parts:
        term = " ".join(str(item).split())
        if term and term.casefold() not in seen:
            seen.add(term.casefold())
            result.append(term)
    return result


def _bounded_hotwords(*sources, max_terms=32, max_chars=768):
    """Merge recognition hints in priority order within Whisper's prompt budget."""
    terms, seen = [], set()
    used_chars = 0
    for source in sources:
        for term in _parse_hotwords(source):
            key = term.casefold()
            if key in seen or len(term) > 60 or len(terms) >= max_terms:
                continue
            added_chars = len(term) + (2 if terms else 0)
            if used_chars + added_chars > max_chars:
                continue
            terms.append(term)
            seen.add(key)
            used_chars += added_chars
    return ", ".join(terms)


_CAPTION_ABBREVIATIONS = re.compile(
    r"(?i)\b(?:e\.g|i\.e|etc|vs|dr|mr|mrs|ms|prof|no|fig|eq|approx)$"
)


def _caption_sentence_boundaries(text):
    """Yield punctuation boundaries without splitting decimals or common abbreviations."""
    for match in re.finditer(r"[。！？!?]+|\.", text or ""):
        token = match.group()
        if token == ".":
            before = text[:match.start()]
            after = text[match.end():]
            if (before[-1:].isdigit() and after[:1].isdigit()) or (
                    after and not after[0].isspace()):
                continue
            if _CAPTION_ABBREVIATIONS.search(before.rstrip()):
                continue
        yield match.end()


def split_caption_sentences(text):
    text = text or ""
    sentences, start = [], 0
    for end in _caption_sentence_boundaries(text):
        sentence = text[start:end].strip()
        if sentence:
            sentences.append(sentence)
        start = end
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


# ---------- Personalization feedback: keep accumulating user-corrected terms into records/learned_terms.json ----------
def _learned_terms_file(cfg, key=None):
    # Per-account file (learned_terms_<keyid>.json) so one user's homophone corrections don't get applied
    # to everyone. The owner / global token keeps the original shared path.
    root = os.path.normpath(os.path.join(HERE, cfg["server"]["records_dir"]))
    if key in (None, "", "owner"):
        return os.path.join(root, "learned_terms.json")
    import voiceprint
    return os.path.join(root, f"learned_terms_{voiceprint._key_id(key)}.json")


def load_learned_terms(cfg, key=None):
    p = _learned_terms_file(cfg, key)
    if not os.path.exists(p):
        return []
    try:
        with open(p, encoding="utf-8") as f:
            return list(json.load(f).get("terms") or [])
    except Exception:
        return []


def add_learned_term(cfg, term, key=None, wrong=None, sid=None):
    """Record a term this account corrected (>=2 chars, deduped) so its later sessions auto-fix the homophone.

    Besides the flat deduped list (used at runtime), append every newly-learned term to an append-only log
    (learned_terms_<keyid>.log.jsonl) with a timestamp and, when known, the wrong->right pair and the session it
    came from. The flat list loses ordering/time; the log is the longitudinal signal for studying how a per-account
    term memory grows from human corrections over time (research only; never read on the hot path)."""
    term = (term or "").strip()
    if len(term) < 2:
        return False
    p = _learned_terms_file(cfg, key)
    data = {"terms": []}
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            pass
    terms = data.get("terms") or []
    if term in terms:
        return False
    terms.append(term)
    data["terms"] = terms
    tmp = p + ".part"                       # write atomically so a concurrent read never sees a truncated file
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    try:                                    # append-only provenance log; best-effort, must never block learning
        rec = {"term": term, "wrong": (wrong or "").strip() or None,
               "sid": sid or None, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with open(p[:-5] + ".log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return True


def course_base_name(title):
    """Strip numbering like "Lesson N/Lecture N/Section N/(N)" to get the base course name. Matches the frontend."""
    t = (title or "").strip()
    t = re.sub(r"\s*(?:\u7b2c\s*\d+\s*[\u8bfe\u8bb2\u8282]|(?:Lecture|Lesson|Session)\s*\d+)\s*$", "", t)
    t = re.sub(r"\s*[（(]\s*\d+\s*[）)]\s*$", "", t)
    return t.strip()


def _jaccard(a, b):
    """Char-set overlap of two strings (0..1). Used to tell whether two separated streams say the same thing."""
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def speaker_name(idx):
    if idx == 0:
        return "Instructor"    # whoever speaks first and speaks the most in a class is almost certainly the teacher
    return "Student " + "ABCDEFG"[(idx - 1) % 7]


def ts(sec):
    s = int(sec)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def configure_whisper_language(asr_config, request):
    translation_source = request.get("translate_from")
    if translation_source == "auto":
        translation_source = MIXED_SOURCE
    asr_config["language"] = resolve_asr_language(
        request.get("recognition_language", FOLLOW_TRANSLATION_SOURCE),
        translation_source,
        asr_config.get("language", DEFAULT_ASR_LANGUAGE),
    )
    return asr_config["language"]


def resolve_translation_pair(request):
    if "translate_from" in request or "translate_to" in request:
        source = request.get("translate_from", "en")
        target = request.get("translate_to", "en")
    else:
        legacy = request.get("translate_mode") or (
            "en2zh" if request.get("translate_en") else "off"
        )
        source, target = {
            "off": ("en", "en"),
            "en2zh": ("en", "zh"),
            "zh2en": ("zh", "en"),
        }.get(legacy, ("en", "en"))
    return validate_translation_pair(source, target)


class Session:
    """One class session."""

    def __init__(self, cfg, loop, emit, title=None, device=None, loopback=False,
                 to_word=False, word_doc="active", append_sid=None, user_key=None):
        self.cfg = cfg
        self.user_key = user_key   # owning account -> per-account learned terms / voiceprint library
        self.loop = loop
        self.emit = emit           # thread-safe broadcast function
        self.title = title
        self.device = device
        self.loopback = loopback
        # to_word: the server writes to Word directly via COM (the browser console uses this path).
        # the Office add-in path has the task pane write via Office.js itself; don't enable both, or it writes twice.
        self.to_word = bool(to_word)
        self.word_doc = word_doc
        self.only_key = False      # only write key lines into Word (the record file always keeps everything)
        self.word = None
        self.corrections = []      # this course's fixed typo corrections, applied right after recognition
        self.course_id = None
        self.course_name = None    # course name when bound, used as subject context for AI correction (more reliable than a hand-typed title)
        self.subjects = []         # selected subject tags (Advanced Mathematics/College Physics...), used as context for AI correction/translation
        self.ai_correct = False    # DeepSeek real-time correction (fixes homophone typos), toggled from the frontend
        self.corrector = None
        self.correct_pool = None
        # Final captions are translated locally after recognition; the original is always emitted first.
        self.translate_from = 'en'   # live translation source language; off when from == to
        self.translate_to = 'en'     # live translation target language
        self.gummy = False   # Gummy backend recognizes + translates in one pass (translation comes inline, not via DeepSeek)
        self.translate_wu = False   # Regional dialect backend: auto-translate each line to standard subtitles
        self.translator = None
        self.wu_translator = None
        self.translate_pool = None
        self.translation_requested = False
        self._translation_closed = threading.Event()
        self._translation_future_lock = threading.Lock()
        self._translation_futures = set()
        self._translation_future_ids = {}
        self._translation_scheduled = set()
        self._translation_capacity = threading.BoundedSemaphore(16)
        self._translation_timeout_s = 20
        self._translation_drain_timeout_s = 8
        # DeepSeek smart segmentation: merge VAD fragments into complete sentences by meaning (toggled from the frontend, whole-sentence mode only)
        self.smart_seg = False
        self.segmenter_ds = None
        self.seg_pool = None
        # opt-in overlapping-speech separation (whole-sentence/VAD mode only): each segment goes through
        # the GPU separation service, splitting simultaneous speakers into two attributed lines.
        self.separate_multi = False
        self.sepworker = None
        self._seg_frags = []       # buffer: fragments not yet formed into sentences [{text,start,end,sid,gap,conf}]
        self._seg_lock = threading.Lock()
        self._seg_busy = False
        self._seg_stopping = False   # stopping: in-flight segmentation workers must not emit anymore (avoids hanging on stop / writing to a closed file)
        self._stopping = False       # shutdown in progress: do not submit new futures to pools
        self._pump_thread = None
        self._partial_busy = False
        self._preview_visible = False
        self._partial_epoch = 0
        self._partial_lock = threading.Lock()
        self._last_partial_t = 0.0
        self._last_partial_samples = 0
        self._emit_lock = threading.Lock()   # serialize emission (worker thread vs stop thread)

        self.tfix = None      # built in start(): course hotwords are merged into cfg after __init__
        self.asr_mode = cfg["asr"].get("mode", "offline")
        self.automatic_fallback = cfg["asr"].get("automatic_fallback") is True
        self.active_provider = cfg["asr"].get("backend", "whisper")
        self.fallback_status = ("standby" if self.automatic_fallback
                                else "offline" if self.asr_mode == "auto" else "not_applicable")
        self.fallback_notice = cfg["asr"].get("auto_local_reason", "")
        self.provider_error = ""
        self._fallback_ready = threading.Event()
        self._fallback_load_error = ""
        self._fallback_notice_sent = False
        self._recovery_attempted = False
        self._recovery_ready_sasr = None
        self._recovery_lock = threading.Lock()
        self._shutdown = threading.Event()
        self._caption_metrics_lock = threading.Lock()
        self._caption_metrics = {
            "normalization_inputs": 0,
            "normalized_captions": 0,
            "normalization_drops": {},
            "persistence_attempts": 0,
            "persisted_captions": 0,
            "persistence_failures": 0,
            "client_delivery_attempts": 0,
            "client_delivered_captions": 0,
            "client_delivery_drops": {},
        }
        self._last_stream_diagnostics = {
            "provider": {}, "stream": {},
            "recovery_audio": {
                "buffered_samples": 0,
                "overflow_dropped_samples": 0,
                "frame_alignment_overlap_samples": 0,
            },
        }

        # two mutually exclusive paths: streaming (the model segments as it listens) or VAD segmentation + whole-sentence recognition
        self.streaming = (not cfg["asr"].get("force_offline")) and (
            (bool(cfg["asr"].get("streaming")) and cfg["asr"].get("backend") == "zipformer")
            or cfg["asr"].get("backend") in ("aliyun_gummy", "aliyun_paraformer", "deepgram"))   # continuous streaming cloud recognizers; force_offline drops back to per-segment recognition
        # Regional dialect backend: auto-translate dialect output to standard subtitles
        self.translate_wu = cfg["asr"].get("backend") == "wenet_ctc"
        self.seg = None if self.streaming else Segmenter(cfg)
        self.sasr = None
        self.spk = SpeakerID(cfg)
        self._utt_recs = []        # [(line_start_sec, voiceprint)] per utterance, for post-hoc global re-clustering at stop
        self.hl = Highlighter(cfg)
        self.for_date = None       # timetable lesson date this recording belongs to (set on start when known)
        worker_cfg = cfg
        if self.automatic_fallback:
            worker_cfg = dict(cfg)
            worker_cfg["asr"] = {**cfg["asr"], "backend": "whisper"}
        self.asr = ASRWorker(worker_cfg, self._on_text, self._on_status)
        records_root = os.path.normpath(os.path.join(HERE, cfg["server"]["records_dir"]))
        # resume recording: append to an existing session (audio/transcript continue, line numbers and timestamps stay continuous)
        self.t_offset = 0.0
        existing_dir = None
        start_line_id = 0
        if append_sid:
            d = os.path.join(records_root, os.path.basename(append_sid))
            if os.path.isdir(d):
                existing_dir = d
                # Continuing a recording must keep the original session's title -- the "start" payload carries the
                # (possibly default) course-name box, which would otherwise overwrite it. Read it back from meta.
                try:
                    with open(os.path.join(d, "meta.json"), "r", encoding="utf-8") as _mf:
                        _old_title = (json.load(_mf) or {}).get("title")
                    if _old_title:
                        title = _old_title
                        self.title = _old_title
                except Exception:
                    pass
                self._rehydrate_for_append(d, records_root)   # if old files were offloaded to OSS, pull them back locally first
                start_line_id, last_end = self._scan_transcript(d)
                self.t_offset = self._audio_duration(d) or last_end
        self.rec = Recorder(records_root, title=title,
                            save_wav=cfg["server"]["save_wav"], existing_dir=existing_dir)
        self._trans_lock = _translation_store_lock(self.rec.dir)
        self.cap = None
        self.names = {}            # {speaker_id: custom name}
        self.running = False
        # shift t0 back by t_offset so elapsed / total duration stay continuous after resuming (blackboard shots aligned by second stay in place)
        self.t0 = time.time() - self.t_offset
        self.line_id = start_line_id
        self.last_speaker = None
        self.para_chars = 0        # how many characters the current paragraph has written
        self.para_start = None     # start second of the current paragraph
        self.pending_key = 0       # manual highlighting: mark the next/previous line
        self.last_line_id = None   # id of the most recently emitted line; manual "mark key" tags it (the line just spoken)
        self.paused = False
        self.dev_info = {}
        self.client_audio_format = {}

    # ---------- resume helpers ----------
    @staticmethod
    def _rehydrate_for_append(session_dir, records_root):
        """Before resuming, if the old transcript/audio was offloaded to OSS and isn't local, pull it back from OSS first."""
        try:
            import oss_store
            if not oss_store.enabled():
                return
        except Exception:
            return
        for fn in ("transcript.jsonl", "audio.wav"):
            local = os.path.join(session_dir, fn)
            if os.path.exists(local):
                continue
            rel = os.path.relpath(local, records_root).replace(os.sep, "/")
            try:
                oss_store.download_to(rel, local)
            except Exception:
                pass

    @staticmethod
    def _scan_transcript(session_dir):
        """Read the old transcript and return (max line number, last line's end second), for continuing numbering/time on resume."""
        maxid, last_end = 0, 0.0
        p = os.path.join(session_dir, "transcript.jsonl")
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        r = json.loads(line)
                        maxid = max(maxid, int(r.get("id", 0)))
                        last_end = max(last_end, float(r.get("end", 0) or 0))
            except Exception:
                pass
        return maxid, last_end

    @staticmethod
    def _audio_duration(session_dir):
        p = os.path.join(session_dir, "audio.wav")
        if os.path.exists(p):
            try:
                import soundfile as sf
                return float(sf.info(p).duration)
            except Exception:
                return 0.0
        return 0.0

    def _owner_id(self):
        """Stable id of the account this recording belongs to (logged-in user = email hash, global token = owner).
        Uses a hash rather than plaintext email, so writing to meta/owner.json and syncing to OSS doesn't leak the account email."""
        from voiceprint import _key_id
        k = self.user_key
        return "owner" if k in (None, "", "owner") else _key_id(k)

    def _build_term_lists(self):
        """Term lists for this session, built at start() rather than __init__: the course's hotwords are merged
        into self.cfg after the session is constructed, so building earlier silently left them out."""
        cfg = self.cfg
        a = cfg["asr"]
        course_hotwords = _parse_hotwords(a.get("_course_hotwords"))
        hotwords = _parse_hotwords(a.get("hotwords"))
        configured_terms = _parse_hotwords(a.get("terms"))
        material_terms = _parse_hotwords(a.get("_material_keyterms"))
        # personalization feedback: terms this account learned from past one-click corrections (per-account,
        # so one user's corrections never leak into everyone else's recognition)
        learned = load_learned_terms(cfg, self.user_key)
        # built-in textbook terms for the subject this class is named after (subject_terms.py)
        records_root = os.path.normpath(os.path.join(HERE, cfg["server"]["records_dir"]))
        subject, subject_local = [], []
        try:
            import subject_terms
            ctx = " ".join([self.title or "", self.course_name or ""] + list(self.subjects or []))
            for name, terms, cloud_only in subject_terms.match(ctx, records_root):
                subject += terms
                subject_local += subject_terms.local_terms(terms, cloud_only)
                print(f"[terms] {name}: {len(terms)} textbook terms", flush=True)
        except Exception as e:
            print(f"⚠️ Subject terms disabled: {e}")

        # homophone term correction: locally fix homophone errors (a correct term transcribed as a same-sounding
        # wrong one) using the term list. Effective on any backend (SenseVoice/Paraformer/whisper).
        self.hl.set_terms(subject + configured_terms + course_hotwords + hotwords + learned + material_terms)
        self.tfix = None
        try:
            from term_fix import TermFixer
            # subject terms: only the subset safe for local replacement (see subject_terms.local_terms);
            # uploaded materials bias recognition and highlighting but never trigger automatic replacement.
            terms = configured_terms + course_hotwords + hotwords + learned + subject_local
            if terms:
                # accent mode: zh/z, n/l, f/h, front/back nasals count as one sound for 3+ character terms
                self.tfix = TermFixer(terms, fuzzy=bool(a.get("accent_fuzzy", True)), include_builtin=False)
        except Exception as e:
            print(f"⚠️ Homophone correction disabled: {e}")

        # the same words, plus the spoken Greek letter names, also go to the cloud recognizer as a hotword
        # vocabulary (cloud_hotwords.py) -- that biases recognition itself, which matters most under an accent
        a.pop("_cloud_hotwords", None)
        words = course_hotwords + configured_terms + material_terms + hotwords + learned + subject
        a["_deepgram_keyterms"] = words
        a["_whisper_hotwords"] = _bounded_hotwords(
            course_hotwords, material_terms, configured_terms, hotwords, learned, subject_local,
        )
        if a.get("greek_symbols", True):
            words += greek.spoken_names()
        if a.get("cloud_hotwords", True) and words:
            a["_cloud_hotwords"] = {
                "words": words, "weight": int(a.get("cloud_hotword_weight", 4)),
                "cache": os.path.join(records_root, "asr_vocabularies.json")}

    # ---------- lifecycle ----------
    def start(self):
        self._build_term_lists()
        # ownership marker: write owner.json as soon as recording starts -- this session's meta isn't persisted until stop,
        # meanwhile the frontend fetches this session's notes/blackboard shots; without the marker, data isolation would wrongly block it with 403 (and log the user out).
        try:
            with open(os.path.join(self.rec.dir, "owner.json"), "w", encoding="utf-8") as f:
                json.dump({"owner": self._owner_id()}, f)
        except Exception:
            pass
        # sync metadata into PG (for indexing; files remain the source of truth). Failure doesn't affect recording.
        try:
            recordings_db.upsert_recording(
                os.path.basename(self.rec.dir),
                owner=self._owner_id(),
                created=time.strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            traceback.print_exc()
        # load the cross-session voiceprint library: when a labeled voice is recognized, use its identity automatically
        try:
            from privacy import consent as privacy_consent
            has_vp_consent = (self.user_key == "owner") or privacy_consent.has_consent(self.user_key, "voiceprint")
            if has_vp_consent and self.cfg.get("speaker", {}).get("enabled", False):
                import voiceprint
                root = os.path.normpath(os.path.join(HERE, self.cfg["server"]["records_dir"]))
                self.spk.set_library(voiceprint.load_library(root, self.user_key),
                                     self.cfg["speaker"].get("voiceprint_threshold", VOICEPRINT_THRESHOLD))
        except Exception:
            pass
        _ds_shared = DeepSeek(self.cfg)
        self.translation_requested = (
            self.translate_from != self.translate_to and not self.translate_wu
        )
        wants_llm = self.ai_correct or self.smart_seg or self.translate_wu
        _ds_alive = wants_llm and _ds_shared.is_reachable()
        if self.ai_correct and _ds_alive:
            self.corrector = _ds_shared
            self.correct_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="aicorrect")
        if self.translate_wu and _ds_alive:
            self.wu_translator = _ds_shared
            self.translate_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="translate")
        elif self.translation_requested:
            from translation import TranslationAdapter
            translation_cfg = self.cfg.get("translation") or {}
            self._translation_timeout_s = max(1, min(120, int(translation_cfg.get("timeout_s", 20))))
            self._translation_drain_timeout_s = max(
                1.0, min(15.0, float(translation_cfg.get("drain_timeout_s", 8)))
            )
            adapter = TranslationAdapter(self.cfg)
            if adapter.local_ready:
                self.translator = adapter
                self.translate_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="translate")
            else:
                self._on_status(adapter.llm.unavailable_reason or "Subtitle translation requires local Ollama.")
        # smart segmentation runs only in whole-sentence (VAD) mode; streaming already segments itself. Without DeepSeek reachable, it falls back to one line per fragment immediately.
        if self.smart_seg and not self.streaming and _ds_alive:
            self.segmenter_ds = _ds_shared
            self.seg_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="smartseg")
        if self.streaming:
            from stream_asr import ProviderStreamingASR
            backend_choice = self.cfg["asr"].get("backend", "whisper")
            self.sasr = ProviderStreamingASR(
                self.cfg,
                on_partial=lambda t: self.emit({"type": "partial", "text": t}),
                provider_name=backend_choice,
                language=self.cfg["asr"].get("language", self.translate_from or "mixed"),
            )
            load_s = self.sasr.load_s
            if self.automatic_fallback:
                threading.Thread(target=self._load_local_fallback, daemon=True,
                                 name="asr-fallback-load").start()
        else:
            load_s = self.asr.load()
            self.asr.start()
            # opt-in overlapping-speech separation: route segments through the GPU separator + dual ASR
            if self.separate_multi:
                try:
                    from sep_worker import SepWorker
                    self.sepworker = SepWorker(self.cfg, self.asr.backend, self, self._on_status)
                    if self.sepworker.ready:
                        self.sepworker.start()
                        self._on_status("Multi-speaker separation enabled (experimental)")
                    else:
                        self.sepworker = None
                        self._on_status("Multi-speaker separation not configured (missing SEP_HOST/SEP_TOKEN); using standard recognition")
                except Exception as e:
                    self.sepworker = None
                    self._on_status(f"Multi-speaker separation failed to start: {type(e).__name__}; using standard recognition")
        word_info = None
        if self.to_word and WordWriter is None:
            self._on_status("Word is not installed on this machine (server deployment); skipped writing to Word. Transcripts are saved to disk normally.")
        elif self.to_word:
            self.word = WordWriter(target=self.word_doc)
            word_info = self.word.start(title=self.title)
            if not word_info["ok"]:
                self._on_status(word_info["error"] or "Cannot connect to Word")
        if (self.device and str(self.device).startswith("browser")) or not audio_mod.HAS_LOCAL_AUDIO:
            # audio is pushed from the web page (phone/tablet mic, or the page's captured "system audio"); no local mic
            self.cap = audio_mod.BrowserCapture(self._on_status)
        else:
            try:
                self.cap = audio_mod.Capture(self.device, self.loopback,
                                             self.cfg["audio"]["gain"], self._on_status,
                                             agc=self.cfg["audio"].get("agc"))
            except Exception as e:
                self._on_status(f"Local audio unavailable ({e}); falling back to browser capture")
                self.cap = audio_mod.BrowserCapture(self._on_status)
        try:
            self.dev_info = self.cap.start()
        except Exception as e:
            if not isinstance(self.cap, audio_mod.BrowserCapture):
                self._on_status(f"Local audio failed ({e}); falling back to browser capture")
                self.cap = audio_mod.BrowserCapture(self._on_status)
                self.dev_info = self.cap.start()
            else:
                raise
        self.dev_info.update({
            "output_sample_rate_hz": audio_mod.TARGET_SR,
            "output_channels": 1,
            **self.client_audio_format,
        })
        self.running = True
        # resume: shift t0 back by t_offset so elapsed/total duration stay continuous and blackboard shots align by second (don't overwrite with a bare time.time())
        self.t0 = time.time() - self.t_offset
        self._pump_thread = threading.Thread(target=self._pump, daemon=True, name="segment")
        self._pump_thread.start()
        return {"model_load_s": round(load_s, 1), **self.dev_info,
                "speaker_error": self.spk.err, "word": word_info}

    def _load_local_fallback(self):
        try:
            self.asr.cfg = {**self.cfg["asr"], "backend": "whisper"}
            self.asr.load()
            if not self._shutdown.is_set():
                self.asr.start()
        except Exception as exc:
            self._fallback_load_error = f"Local Faster Whisper fallback failed to load ({type(exc).__name__})."
        finally:
            self._fallback_ready.set()

    def _maybe_auto_fallback(self):
        if (not self.automatic_fallback or not self.streaming or not self.sasr
                or self._shutdown.is_set()):
            return False
        provider = self.sasr.provider
        if getattr(provider, "name", "") != "deepgram":
            return False
        cloud_status = provider.status(self.sasr.session_id)
        if not cloud_status["error"] and cloud_status["state"] not in ("failed", "closed"):
            return False
        reason = cloud_status["error"] or "Deepgram disconnected unexpectedly."
        if not self._fallback_ready.is_set():
            self.fallback_status = "loading"
            if not self._fallback_notice_sent:
                self.fallback_notice = f"Deepgram unavailable ({reason}); loading local Faster Whisper."
                self._on_status(self.fallback_notice)
                self._fallback_notice_sent = True
            return False
        if self._fallback_load_error or not self.asr.ready or not self.asr.running:
            self.fallback_status = "failed"
            self.provider_error = self._fallback_load_error or "Local Faster Whisper fallback is not ready."
            if self.fallback_notice != self.provider_error:
                self.fallback_notice = self.provider_error
                self._on_status(self.provider_error)
            self._fallback_notice_sent = True
            return False

        stream = self.sasr
        pending_final = stream.drain_pending_finals()
        if pending_final is not None:
            self._dispatch(pending_final)
        self._last_stream_diagnostics = stream.diagnostics_snapshot()
        frames, start_sample, dropped_seconds = stream.take_recovery_frames()
        provider.close(self.sasr.session_id)
        self.streaming = False
        self.active_provider = "whisper"
        self.fallback_status = "local-fallback"
        self.provider_error = ""
        self.seg = Segmenter(self.cfg)
        self.seg.pos = start_sample
        self.seg.last_end = start_sample
        self.sasr = None
        self._invalidate_preview()
        if dropped_seconds > 0:
            self.fallback_notice = (
                f"Switched to local Faster Whisper; the recovery buffer overflowed by about "
                f"{dropped_seconds:.1f}s, so that audio may be missing."
            )
        else:
            self.fallback_notice = (
                "Switched to local Faster Whisper after a Deepgram interruption. "
                "The session will stay local to avoid provider switching."
            )
        self._on_status(self.fallback_notice)
        for frame in frames:
            utterance = self.seg.push(frame)
            if utterance is not None:
                self._dispatch(utterance)
        self._start_deepgram_recovery_probe()
        return True

    def _start_deepgram_recovery_probe(self):
        if self._recovery_attempted or self._shutdown.is_set():
            return
        self._recovery_attempted = True
        threading.Thread(target=self._probe_deepgram_recovery, daemon=True,
                         name="asr-recovery-probe").start()

    def _probe_deepgram_recovery(self):
        from stream_asr import ProviderStreamingASR
        probe = None
        try:
            self.fallback_status = "recovering"
            self.fallback_notice = "Local transcription is active; checking whether Deepgram has recovered."
            self._on_status(self.fallback_notice)
            for _ in range(15):
                if self._shutdown.wait(1):
                    return
            probe = ProviderStreamingASR(
                self.cfg, provider_name="deepgram",
                language=self.cfg["asr"].get("language", "mixed"))
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and not self._shutdown.is_set():
                state = probe.provider.status(probe.session_id)
                if state["state"] == "connected":
                    if self._shutdown.is_set():
                        break
                    with self._recovery_lock:
                        if self._shutdown.is_set():
                            break
                        self._recovery_ready_sasr = probe
                    probe = None
                    self.fallback_status = "recovery-ready"
                    self.fallback_notice = (
                        "Deepgram is available again; switching back at the next transcription boundary."
                    )
                    self._on_status(self.fallback_notice)
                    return
                if state["state"] in ("failed", "closed"):
                    return
                self._shutdown.wait(0.1)
        except Exception as exc:
            self.provider_error = f"Deepgram recovery check failed ({type(exc).__name__})."
        finally:
            if probe is not None:
                probe.provider.close(probe.session_id)
            if self.fallback_status == "recovering":
                self.fallback_status = "local-fallback"

    def _resume_deepgram_at_boundary(self):
        probe = self._recovery_ready_sasr
        if probe is None or self.streaming or self.seg is None:
            return False
        if self.asr.busy or self.asr.backlog:
            return False
        state = probe.provider.status(probe.session_id)
        if state["state"] != "connected" or state["error"]:
            probe.provider.close(probe.session_id)
            self._recovery_ready_sasr = None
            self.fallback_status = "local-fallback"
            self.fallback_notice = "Deepgram recovery did not remain healthy; continuing offline."
            self._on_status(self.fallback_notice)
            return False
        probe.samples = self.seg.pos
        probe.provider_time_offset = probe.samples / 16000
        probe.buf_start_sample = probe.samples
        probe.seg_start = self.seg.last_end / 16000
        self.sasr = probe
        self._recovery_ready_sasr = None
        self.streaming = True
        self.active_provider = "deepgram"
        self.fallback_status = "recovered"
        self.fallback_notice = "Deepgram recovered; transcription resumed at a safe boundary."
        self.provider_error = ""
        self._on_status(self.fallback_notice)
        return True

    def stop(self):
        self._shutdown.set()
        self.running = False
        self._seg_stopping = True    # in-flight segmentation workers stop emitting from now on, so shutdown isn't held up by them
        if self.cap:
            preserve_cloud_tail = (
                isinstance(self.cap, audio_mod.BrowserCapture)
                and self.streaming and self.sasr is not None
                and getattr(self.sasr.provider, "name", "") == "deepgram"
            )
            if isinstance(self.cap, audio_mod.BrowserCapture):
                self.cap.stop(pad_tail=not preserve_cloud_tail)
            else:
                self.cap.stop()
        if self._pump_thread is not None and self._pump_thread.is_alive():
            self._pump_thread.join(timeout=2.0)
        with self._recovery_lock:
            if self._recovery_ready_sasr is not None:
                self._recovery_ready_sasr.provider.close(self._recovery_ready_sasr.session_id)
                self._recovery_ready_sasr = None
        # Drain any frames already queued by capture before flushing VAD
        if self.cap and not self.paused:
            while True:
                try:
                    frame = self.cap.frames.get_nowait()
                except Exception:
                    break
                self.rec.write_audio(frame)
                try:
                    utt = (self.sasr or self.seg).push(frame)
                except Exception:
                    utt = None
                if utt is not None:
                    self._dispatch(utt)
        tail = (self.sasr or self.seg).flush()
        if tail is not None:
            self._dispatch(tail)
        if self.sepworker is not None:
            # let the separation worker finish the segments still in its queue before we tear down (its ASR backend is self.asr's)
            _deadline = time.time() + 30
            while (self.sepworker.backlog > 0 or self.sepworker.busy) and time.time() < _deadline:
                time.sleep(0.2)
            self.sepworker.stop()
        # Drain queued ASR utterances and wait for the ASR thread BEFORE shutting down pools or writing meta.json
        self.asr.stop(wait=True, timeout=25.0)
        # smart segmentation: don't wait on in-flight DeepSeek calls (or stop would hang for a dozen seconds); _seg_stopping is already set,
        # so when that worker returns it won't emit either. Just flush the not-yet-formed fragments in the buffer one by one, don't lose the last half-sentence.
        if self.seg_pool is not None:
            self.seg_pool.shutdown(wait=False)
        self._seg_flush_all()
        self._stopping = True
        if self.correct_pool is not None:
            self.correct_pool.shutdown(wait=False)   # drop unfinished corrections; don't hold up stopping
        if self.translate_pool is not None:
            if self.translate_wu:
                self.translate_pool.shutdown(wait=False)
            else:
                self._drain_translation_pool()
        if self.word is not None:
            self.word.close()
        meta = {
            "title": self.title,
            # the timetable lesson this belongs to, when recording was started from the calendar
            **({"sched_date": self.for_date} if self.for_date else {}),
            "owner": self._owner_id(),       # this session's owning account (a hash, no plaintext email) -- data isolation filters by it
            # persist the selected subject tags (Advanced Mathematics/College Physics...), used for tag-based aggregation; on stop, meta is written to both meta.json and PG
            "tags": [t for t in (self.subjects or []) if isinstance(t, str) and t.strip()],
            "duration_s": round(time.time() - self.t0, 1),
            "lines": self.line_id,   # after resuming, this is the cumulative total line count
            "device": self.dev_info,
            "backend": self.active_provider,
            "asr_mode": self.asr_mode,
            "fallback_status": self.fallback_status,
            "streaming": self.streaming,
            "model": self.cfg["asr"]["model"],
            "rtf": round((self.sasr.rtf if self.streaming else self.asr.rtf), 2),
            # language pair: translate_from is also the recognized source language for the multilingual (Gummy)
            # backend; translate_to is the live-translation target (equal to from == translation off). Recorded so
            # the research corpus can build a labelled parallel set (source -> target) per session.
            "translate_from": self.translate_from,
            "translate_to": self.translate_to,
            "speakers": [{**s, "name": self.name_of(s["id"])} for s in self.spk.stats()],
        }
        # register each speaker voiceprint captured this time into the global dedup library: the same person (regardless of session/account) is stored only once.
        try:
            import voiceprint
            root = os.path.normpath(os.path.join(HERE, self.cfg["server"]["records_dir"]))
            # Hold the registry lock across the whole load -> register-batch -> save. Many sessions end at
            # once (a class period finishing); without this each thread loads its own snapshot and the last
            # save wins, silently discarding the other sessions' newly-registered voiceprints.
            with voiceprint._REG_LOCK:
                reg = voiceprint.load_registry(root)
                for s in self.spk.stats():
                    emb = self.spk.centroid_of(s["id"])
                    if emb is not None:
                        voiceprint.register(root, emb, seconds=s.get("seconds", 0), reg=reg)
                voiceprint.save_registry(root, reg)
        except Exception:
            traceback.print_exc()
        res = self.rec.finish(meta)
        # Persist to PG here (in the executor thread), not only in the WS "stop" handler: a multi-hour
        # recording's stop() (voiceprint + reclustering) runs long, and if the client disconnects during it
        # the awaiting coroutine is cancelled before its upsert runs -- meta.json gets written but PG stays
        # NULL, so the dashboard shows 0s. Writing it right after meta.json keeps the two in lockstep.
        try:
            recordings_db.upsert_recording(
                os.path.basename(res),
                title=meta.get("title"),
                owner=meta.get("owner"),
                duration_s=meta.get("duration_s"),
                course_id=getattr(self, "course_id", None) or None,
                meta=meta)
        except Exception:
            traceback.print_exc()
        # Global speaker re-clustering: online clustering is greedy + reuses the previous speaker for short
        # sentences, which on far-field/quiet audio collapses several people into one. Re-embed every line and
        # cluster them all together for a better split. Runs async so it never delays stop; it rewrites
        # transcript.jsonl in place and the session page shows the corrected speakers on reload.
        if self.cfg.get("speaker", {}).get("recluster", True):
            sess_dir, spk, recs, cfg_ref = self.rec.dir, self.spk, list(self._utt_recs), self.cfg
            emit_fn, rc_sid = self.emit, os.path.basename(self.rec.dir)
            def _rc():
                changed = False
                try:
                    # Far-field voiceprints are too noisy to cluster reliably, so first try DeepSeek relabeling
                    # by conversation logic (who asks/answers, addressing, coherence). Fall back to voiceprint
                    # global re-clustering if that's off / DeepSeek isn't ready / the model output doesn't line up.
                    if cfg_ref.get("speaker", {}).get("llm_relabel", True):
                        try:
                            from summarize import relabel_session
                            if relabel_session(sess_dir, cfg_ref, recs):
                                print(f"[relabel] {rc_sid} Speakers re-assigned by conversational logic (DeepSeek)", flush=True)
                                changed = True
                        except (ImportError, AttributeError):
                            pass
                        except Exception:
                            traceback.print_exc()
                    if not changed:
                        from speaker import recluster_session
                        if recluster_session(sess_dir, cfg_ref, recs, spk, speaker_name):
                            print(f"[recluster] {rc_sid} Speakers globally reclustered (voiceprint)", flush=True)
                            changed = True
                except Exception:
                    traceback.print_exc()
                # The rewrite changed the persisted speaker assignments; tell the still-connected client to
                # re-fetch so the "just recorded" view matches what it will show after exit + reopen (no divergence).
                if changed:
                    try:
                        emit_fn({"type": "reclustered", "sid": rc_sid})
                    except Exception:
                        pass
            threading.Thread(target=_rc, daemon=True).start()
        return res, meta

    def _emit_partial_async(self, audio_snap, epoch):
        try:
            txt = self.asr.transcribe_preview(
                audio_snap, is_current=lambda: (epoch == self._partial_epoch and self.running
                                                and not self.paused and not self._stopping))
            if txt and self.running and not self._stopping and not self.paused and getattr(self.seg, "speaking", False):
                if self.tfix is not None:
                    _, txt, _ = self.tfix.fix(txt)
                if self.corrections:
                    txt = Library.apply_corrections(txt, self.corrections)
                if self.cfg["asr"].get("greek_symbols", True):
                    txt, _ = greek.normalize(txt)
                txt = (txt or "").strip()
                with self._partial_lock:
                    if (txt and epoch == self._partial_epoch and self.running and not self._stopping and not self.paused
                            and getattr(self.seg, "speaking", False)):
                        self._preview_visible = True
                        self.emit({"type": "partial", "text": txt})
        finally:
            self._partial_busy = False

    # ---------- capture -> segmentation ----------
    def _pump(self):
        while self.running:
            try:
                frame = self.cap.frames.get(timeout=0.5)
            except Exception:
                continue
            if self.paused:
                continue
            self.rec.write_audio(frame)
            if (not self.streaming and getattr(self, "_recovery_ready_sasr", None) is not None
                    and not self.seg.speaking):
                self._resume_deepgram_at_boundary()
            was_speaking = not self.streaming and self.seg.speaking
            try:
                utt = (self.sasr or self.seg).push(frame)
            except Exception as e:
                if getattr(self, "automatic_fallback", False):
                    self.provider_error = f"Deepgram streaming failed ({type(e).__name__})."
                    self._maybe_auto_fallback()
                else:
                    self._on_status(f"{'Streaming ASR' if self.streaming else 'VAD'} error: {e}")
                continue
            if utt is not None:
                self._dispatch(utt)
            if getattr(self, "automatic_fallback", False):
                self._maybe_auto_fallback()
            if utt is None and was_speaking and self.seg is not None and not self.seg.speaking:
                self._invalidate_preview()
            elif (utt is None and not self.streaming and self.sepworker is None
                  and self.seg is not None and self.seg.speaking):
                if self._partial_busy or self.segmenter_ds:
                    continue
                now = time.monotonic()
                window = self.asr.preview_window_frames(len(self.seg.buf), self.seg.silence_run,
                                                        self._last_partial_samples, self._last_partial_t, now)
                if window:
                    with self._partial_lock:
                        if self.paused or not self.running:
                            continue
                        self._partial_busy = True
                        self._last_partial_samples = len(self.seg.buf) * 512
                        self._last_partial_t = now
                        epoch = self._partial_epoch
                    audio_snap = np.concatenate(self.seg.buf[-window:])
                    threading.Thread(target=self._emit_partial_async,
                                     args=(audio_snap, epoch), daemon=True).start()

    def _invalidate_preview(self):
        with self._partial_lock:
            self._partial_epoch += 1
            self._last_partial_samples = 0
            self._last_partial_t = 0.0
            if self._preview_visible:
                self._preview_visible = False
                self.emit({"type": "partial", "text": ""})

    def _dispatch(self, utt):
        self._invalidate_preview()
        if self.sepworker is not None and not self.streaming:
            # overlapping-speech mode: hand the raw segment to the sep worker; it separates, recognizes and
            # does speaker id on the separated streams (voiceprint touched only from that one thread here).
            self.sepworker.submit(utt, None)
            return
        speaker_started = time.perf_counter()
        sid, conf = self.spk.identify(utt.audio)
        self._utt_recs.append((utt.start, self.spk.last_emb))   # keep this utterance's voiceprint for stop-time re-clustering
        self._apply_merges()
        meta = {"speaker_id": sid, "speaker_conf": round(conf, 3)}
        meta.update(getattr(utt, "provider_metadata", {}) or {})
        if self.streaming:
            # the streaming path already finished recognition inside push, so go straight to the emit logic
            self._on_text(utt, meta, utt.text, utt.proc_s)
        else:
            meta["speaker_ms"] = round((time.perf_counter() - speaker_started) * 1000, 1)
            meta["vad_buffered_ms"] = round(max(0, self.seg.pos / 16000 - utt.end) * 1000, 1)
            self.asr.submit(utt, meta)

    def _safe_embed(self, audio):
        try:
            return self.spk.embed(audio) if (self.spk.enabled and self.spk.ex is not None) else None
        except Exception:
            return None

    def _emit_separated(self, utt, pairs, t0):
        """Called from the SepWorker thread. `pairs` is [(audio, text), ...] -- one entry (single speaker /
        fail-open) or two (candidate overlap). Assign speaker ids on the separated streams, force the two
        overlapping streams to two DISTINCT speakers (so simultaneous voices don't both collapse onto the
        one enrolled voiceprint, e.g. everyone showing up as 'Instructor'), then emit."""
        mc = self.cfg["asr"].get("min_chars", 2)
        proc = time.time() - t0
        pairs = [(a, t) for (a, t) in pairs if a is not None and len(t) >= mc]
        if not pairs:
            return
        if len(pairs) == 1:
            a, txt = pairs[0]
            sid, conf = self.spk.identify(utt.audio)   # single speaker: use the clean MIXED audio, not the artifacted separated stream (better library match, no drift)
            self._utt_recs.append((utt.start, self.spk.last_emb))
            self._apply_merges()
            self._on_text(utt, {"speaker_id": sid, "speaker_conf": round(conf, 3)}, txt, proc)
            return
        (a1, t1), (a2, t2) = pairs[0], pairs[1]
        e1, e2 = self._safe_embed(a1), self._safe_embed(a2)
        # collapse to a single speaker when the two streams are really the same voice (separation duplicated it)
        # or say near the same thing -- avoids a spurious second line on non-overlapping segments.
        same_voice = (e1 is not None and e2 is not None
                      and float(np.dot(e1, e2)) >= self.spk.merge_threshold)
        if same_voice or _jaccard(t1, t2) > 0.5:
            a, txt = (a1, t1) if len(t1) >= len(t2) else (a2, t2)
            sid, conf = self.spk.identify(utt.audio)   # single speaker: use the clean MIXED audio, not the artifacted separated stream (better library match, no drift)
            self._utt_recs.append((utt.start, self.spk.last_emb))
            self._apply_merges()
            self._on_text(utt, {"speaker_id": sid, "speaker_conf": round(conf, 3)}, txt, proc)
            return
        # genuine overlap: two different people. Assign each stream a speaker, forced distinct.
        sid1, c1 = self.spk.identify(a1)
        self._utt_recs.append((utt.start, self.spk.last_emb))
        sid2, c2 = self.spk.identify(a2)
        self._utt_recs.append((utt.start, self.spk.last_emb))
        if sid2 == sid1:                       # online clusterer merged them -> force stream 2 to its own centroid
            sid2 = self.spk.add_speaker(e2, a2.size / 16000.0)
        # both matched the same enrolled name (e.g. both -> 'Instructor')? keep the closer one, demote the other to a default name.
        n1, n2 = self.spk.match_name(sid1), self.spk.match_name(sid2)
        if n1 and n1 == n2:
            s1 = self.spk.lib_sim(e1, n1) if e1 is not None else -1.0
            s2 = self.spk.lib_sim(e2, n2) if e2 is not None else -1.0
            loser = sid2 if s1 >= s2 else sid1
            self.names.setdefault(loser, speaker_name(loser))   # override the wrong library match, keep them distinct
        self._apply_merges()
        self._on_text(utt, {"speaker_id": sid1, "speaker_conf": round(c1, 3)}, t1, proc)
        self._on_text(utt, {"speaker_id": sid2, "speaker_conf": round(c2, 3)}, t2, proc)

    # ---------- recognition result -> Word ----------
    def _on_text(self, utt, meta, text, proc_s, translation=""):
        self._caption_count("normalization_inputs")
        post_started = time.perf_counter()
        # first apply homophone term correction (mapping/range/derivative...), then this course's fixed corrections.
        # both paths (the whole-sentence ASRWorker callback and the direct streaming call) go through here, so one place covers all.
        raw_text = text
        term_changes = []
        term_corrections = []
        if self.tfix is not None:
            _, text, term_corrections = self.tfix.fix_with_details(text)
            term_changes = [(edit["original"], edit["replacement"]) for edit in term_corrections]
        # fixed errors like "Green's formula" being misheard as "Green Company" are corrected here in one pass,
        # so what's written to the doc, saved to disk, and highlighted afterward is all the corrected text.
        if self.corrections:
            text = Library.apply_corrections(text, self.corrections)
        # Greek letter names -> symbols (lambda -> λ, 2pi -> 2π); after the course corrections so a
        # course rule can still target the spoken form.
        if self.cfg["asr"].get("greek_symbols", True):
            text, _ = greek.normalize(text)
        text = (text or "").strip()
        if not text:
            self._caption_drop("normalization_drops", "empty_after_normalization")
            return
        self._caption_count("normalized_captions")
        sid = meta["speaker_id"]
        conf = round(meta.get("speaker_conf", 0), 3)
        provenance = {"raw_segment_text": raw_text, "term_changes": term_changes,
                      "term_corrections": term_corrections,
                      "source_segments": [{"start": utt.start + self.t_offset, "end": utt.end + self.t_offset,
                                           "raw_text": raw_text, "term_corrections": term_corrections}]}
        asr_metadata = {key: value for key, value in meta.items() if key.startswith("asr_")}
        if asr_metadata:
            provenance["asr"] = asr_metadata
        # smart segmentation on (and recording) -> buffer first, let DeepSeek merge into whole sentences by meaning before emitting;
        # otherwise each VAD fragment becomes a line directly (the old behavior).
        # A Gummy segment carries its own translation, aligned 1:1 with this text, so it must not go through the
        # smart-segmentation buffer (which would merge/split and decouple the translation) -- emit it directly.
        if self.smart_seg and self.seg_pool and self.segmenter_ds and self.running and not translation:
            self._seg_feed(text, utt.start, utt.end, sid, utt.gap_before, conf, provenance)
        else:
            if "asr_queue_ms" in meta:
                provenance["timing_ms"] = {"asr_queue": meta["asr_queue_ms"],
                                           "asr_decode_and_clean": round(proc_s * 1000, 1),
                                           "text_correction": round((time.perf_counter() - post_started) * 1000, 1)}
                for source, stage in (("speaker_ms", "speaker"), ("vad_buffered_ms", "vad_buffered_audio")):
                    if source in meta:
                        provenance["timing_ms"][stage] = meta[source]
            self._emit_line(text, utt.start, utt.end, sid, utt.gap_before, conf, proc_s, translation,
                            provenance=provenance)

    def _emit_line(self, text, start, end, sid, gap, conf, proc_s=0.0, translation="", provenance=None):
        """Write a line (possibly merged from multiple fragments) to disk and push it to the frontend. line_id/paragraph state are maintained here.
        Serialized with a lock: the smart-segmentation worker thread and the stop wrap-up thread may call it concurrently.
        If a paragraph contains multiple sentences, split it at sentence-ending punctuation without breaking decimals or common abbreviations."""
        sents = split_caption_sentences(text)
        with self._emit_lock:
            if len(sents) <= 1:
                self._emit_line_locked(text, start, end, sid, gap, conf, proc_s, translation, provenance)
            else:
                # a multi-sentence segment: the segment-level translation is attached to the first line only
                for i, s in enumerate(sents):
                    self._emit_line_locked(s, start, end, sid,
                                           gap if i == 0 else 0.0, conf,
                                           proc_s if i == 0 else 0.0,
                                           translation if i == 0 else "", provenance)

    def _emit_line_locked(self, text, start, end, sid, gap, conf, proc_s=0.0, translation="", provenance=None):
        p = self.cfg["paragraph"]
        speaker_changed = (self.last_speaker is not None and sid != self.last_speaker)
        # some teachers talk for over ten minutes without pausing, and relying on pauses alone would produce one giant paragraph,
        # so add two more gates: a max character count and a max duration per paragraph.
        too_long = (self.para_chars >= p["max_para_chars"]
                    or (self.para_start is not None
                        and end - self.para_start >= p["max_para_seconds"]))
        new_para = (
            self.last_speaker is None
            or gap >= p["new_para_gap_ms"] / 1000.0
            or (p["break_on_speaker_change"] and speaker_changed)
            or too_long
        )
        if new_para:
            self.para_chars = len(text)
            self.para_start = start
        else:
            self.para_chars += len(text)

        highlight_started = time.perf_counter()
        kind, score, reasons = self.hl.judge(text, start)
        if self.pending_key > 0:
            kind, self.pending_key = "key", 0
            reasons = reasons + ["Manual tag"]

        spans = self.hl.spans(text, reasons)
        highlight_elapsed = time.perf_counter() - highlight_started
        self.line_id += 1
        off = self.t_offset          # resume: append to the old timeline (off=0 when a new session starts from 0)
        rec = {
            "id": self.line_id,
            "start": round(start + off, 2),
            "end": round(end + off, 2),
            "ts": ts(start + off),
            "gap": round(gap, 2),
            "speaker_id": sid,
            "speaker": self.caption_speaker_name(sid, conf),
            "speaker_conf": conf,
            "text": text,
            "kind": kind,
            "score": score,
            "reasons": reasons,
            "highlight_spans": spans,
            "new_para": bool(new_para),
            "proc_s": round(proc_s, 2),
        }
        if getattr(self, "translation_requested", False):
            rec["translation_status"] = "pending"
        self.last_speaker = sid
        self.last_line_id = self.line_id
        if provenance:
            rec.update(provenance)
            if "timing_ms" in provenance:
                rec["timing_ms"] = {**provenance["timing_ms"], "highlight": round(highlight_elapsed * 1000, 1)}
        self._caption_count("persistence_attempts")
        try:
            self.rec.write(rec)
            self._caption_count("persisted_captions")
        except Exception as e:
            self._caption_count("persistence_failures")
            self._on_status(f"Failed to write record: {e}")
        if self.word is not None and not (self.only_key and not kind):
            self.word.push(rec)
        self._caption_count("client_delivery_attempts")
        self.emit({"type": "line", **self._public_caption(rec)})
        # AI real-time correction: emit the original instantly, then asynchronously let DeepSeek fix homophone typos and push line_update when done
        if not self._stopping and self.ai_correct and self.correct_pool and self.corrector and self.corrector.ready:
            try:
                self.correct_pool.submit(self._ai_correct, rec["id"], rec["ts"], text, rec["highlight_spans"])
            except RuntimeError:
                pass
        # Original caption delivery is independent of translation availability and latency.
        if translation:
            try:
                self._save_translation(rec["id"], translation)
            except (OSError, ValueError, TypeError) as exc:
                traceback.print_exc()
                self._set_translation_status(rec["id"], "failed", f"Could not persist translation: {exc}")
        if not self._stopping and self.translate_wu and self.translate_pool and self.wu_translator:
            self._schedule_translation(rec["id"], text, "wu", "zh")
        elif not self._stopping and getattr(self, "translation_requested", False):
            self._schedule_translation(
                rec["id"], text, self.translate_from, self.translate_to
            )

    # ---------- DeepSeek smart segmentation ----------
    @staticmethod
    def _public_caption(record):
        private = {"raw_segment_text", "term_changes", "term_corrections", "source_segments"}
        return {key: value for key, value in record.items() if key not in private}
    SEG_FORCE_FRAGS = 12       # too many buffered fragments and still no sentence -> force emit fragment by fragment (safety valve)
    SEG_FORCE_CHARS = 140

    @classmethod
    def _norm_seg(cls, s):
        return "".join(char for char in (s or "") if not char.isspace() and not unicodedata.category(char).startswith("P"))

    def _seg_feed(self, text, start, end, sid, gap, conf, provenance=None):
        with self._seg_lock:
            # speaker changed: definitely a sentence boundary; force-emit what's buffered first, don't merge two people's words into one sentence
            force = bool(self._seg_frags and sid != self._seg_frags[-1]["sid"])
            if force:
                pending = self._seg_frags
                self._seg_frags = []
            else:
                pending = None
            self._seg_frags.append({"text": text, "start": start, "end": end,
                                    "sid": sid, "gap": gap, "conf": conf, "provenance": provenance})
            buf = "".join(f["text"] for f in self._seg_frags)
        if pending:
            for f in pending:
                self._emit_line(f["text"], f["start"], f["end"], f["sid"], f["gap"], f["conf"], provenance=f.get("provenance"))
        self.emit({"type": "partial", "text": buf})   # live preview of the content being accumulated for this line
        self._seg_flush_maybe()

    def _seg_flush_maybe(self):
        if not self.running:
            return   # during shutdown, _seg_flush_all handles the wrap-up; don't submit tasks to the (soon-to-close) thread pool
        with self._seg_lock:
            if self._seg_busy or not self._seg_frags:
                return
            n = len(self._seg_frags)
            chars = sum(len(f["text"]) for f in self._seg_frags)
            buf_text = "".join(f["text"] for f in self._seg_frags)
            # once sentence-ending punctuation appears in the buffer -> emit immediately (_emit_line splits on punctuation), no more waiting for DeepSeek;
            # only hand off to smart segmentation while there's no sentence-ending punctuation yet (a half-sentence). The character/count safety valves still backstop.
            buf_has_end = any(end == len(buf_text.rstrip()) for end in _caption_sentence_boundaries(buf_text)) \
                or len(split_caption_sentences(buf_text)) > 1
            if buf_has_end or n >= self.SEG_FORCE_FRAGS or chars >= self.SEG_FORCE_CHARS:
                frags = self._seg_frags
                self._seg_frags = []
                snapshot = None
            else:
                self._seg_busy = True
                snapshot = list(self._seg_frags)
                frags = None
        if frags:
            for f in frags:
                self._emit_line(f["text"], f["start"], f["end"], f["sid"], f["gap"], f["conf"], provenance=f.get("provenance"))
            self.emit({"type": "partial", "text": ""})
            return
        self.seg_pool.submit(self._seg_worker, snapshot)

    def _seg_worker(self, snapshot):
        try:
            out = self.segmenter_ds.segment([f["text"] for f in snapshot], topic=self.title or "")
            self._seg_apply(snapshot, out)
        except Exception:
            self.segmenter_ds = None
            if not self._seg_stopping:
                self._seg_flush_all()
        finally:
            with self._seg_lock:
                self._seg_busy = False
            if self.segmenter_ds is not None:
                self._seg_flush_maybe()   # new fragments may have accumulated during processing

    def _seg_apply(self, snapshot, out):
        commit_texts = []
        if isinstance(out, dict) and isinstance(out.get("commit"), list):
            commit_texts = [(c.get("text") or "").strip()
                            for c in out["commit"] if (c.get("text") or "").strip()]
        if not commit_texts:
            return
        # don't trust the n DeepSeek reports (it miscounts); instead, strip punctuation from each merged sentence and greedily match it back against the leading fragments,
        # to determine how many fragments each sentence actually consumed. If it doesn't line up, drop the whole batch (better to skip this round than misalign/lose/duplicate text).
        norm = [self._norm_seg(f["text"]).lower() for f in snapshot]
        groups = []
        i = 0
        for s in commit_texts:
            target = self._norm_seg(s).lower()
            if not target:
                return
            acc, j = "", i
            while j < len(snapshot) and len(acc) < len(target):
                acc += norm[j]
                j += 1
            # exact content match: the merged sentence with punctuation stripped must be character-for-character identical to the consumed fragments (DeepSeek may only add punctuation).
            # if DeepSeek drops/changes characters or breaks mid-fragment causing misalignment, drop the whole batch ->
            # fall back to one line per fragment; rather not merge than lose content (fixes "the first half of the sentence was dropped").
            if j == i or acc != target:
                return
            groups.append((i, j))
            i = j
        if not groups:
            return
        consumed = i
        with self._seg_lock:
            if self._seg_stopping:
                return   # recording is ending; _seg_flush_all handles the wrap-up, workers must not emit anymore
            # concurrency check: the leading `consumed` fragments in the buffer must still be the ones from the snapshot (aligned by start)
            if len(self._seg_frags) < consumed:
                return
            if any(self._seg_frags[k]["start"] != snapshot[k]["start"] for k in range(consumed)):
                return
            taken = self._seg_frags[:consumed]
            self._seg_frags = self._seg_frags[consumed:]
            remain = "".join(f["text"] for f in self._seg_frags)
        for (a, b), s in zip(groups, commit_texts):
            grp = taken[a:b]
            sources = [source for fragment in grp for source in (fragment.get("provenance") or {}).get("source_segments", [])]
            self._emit_line(s, grp[0]["start"], grp[-1]["end"], grp[0]["sid"],
                            grp[0]["gap"], min(g["conf"] for g in grp),
                            provenance={"source_segments": sources})
        self.emit({"type": "partial", "text": remain})

    def _seg_flush_all(self):
        """On stop, emit the not-yet-formed fragments one by one; don't lose content."""
        with self._seg_lock:
            frags = self._seg_frags
            self._seg_frags = []
        for f in frags:
            self._emit_line(f["text"], f["start"], f["end"], f["sid"], f["gap"], f["conf"], provenance=f.get("provenance"))
        if frags:
            self.emit({"type": "partial", "text": ""})

    # a generic default course name like "Class 08-01 21:30" carries no subject info; don't let it mislead correction
    _GENERIC_TITLE = re.compile(r"^(?:Course|Class|Lecture)\s*\d{1,2}-\d{1,2}\s*\d{1,2}:\d{2}$")

    def _correction_topic(self):
        """Subject context for AI correction/translation: prefer the selected subject tags, then the bound course name, then a non-generic hand-typed title."""
        if self.subjects:
            return ", ".join(self.subjects[:3])
        if self.course_name and self.course_name.strip():
            return self.course_name.strip()
        t = (self.title or "").strip()
        if t and not self._GENERIC_TITLE.match(t):
            return t
        return ""

    def _course_is_english(self):
        s = ((self.course_name or "") + " " + (self.title or "") + " " + " ".join(self.subjects)).lower()
        return ("english" in s) or ("\u82f1\u8bed" in s) or ("\u82f1\u6587" in s)

    def _should_translate_lang(self, text, from_lang):
        """Whether this line carries enough content in the source language to be worth translating.
        Kept lenient — a session is normally spoken in one language — while filtering empty/mismatched lines."""
        t = (text or "").strip()
        if len(t) < 1:
            return False
        if from_lang == 'zh':
            zh = sum(1 for c in t if "\u4e00" <= c <= "\u9fff")
            return zh >= 2
        if from_lang in ('en', 'fr', 'de', 'it', 'es'):
            # Latin letters, incl. accented ones (Latin-1/Latin Extended)
            latin = sum(1 for c in t if c.isalpha() and (c.isascii() or ord(c) < 0x250))
            if latin < 6:
                return False
            # In a non-English class, only translate lines that are mostly Latin (avoid translating stray words)
            if from_lang == 'en' and not self._course_is_english():
                zh = sum(1 for c in t if "\u4e00" <= c <= "\u9fff")
                return latin >= zh
            return True
        if from_lang == 'ru':
            cyr = sum(1 for c in t if "Ѐ" <= c <= "ӿ")
            return cyr >= 3
        if from_lang == 'ja':
            ja = sum(1 for c in t if "\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff")
            return ja >= 1
        if from_lang == 'ko':
            ko = sum(1 for c in t if "가" <= c <= "힣")
            return ko >= 1
        return len(t) >= 2

    def _translations_path(self):
        return os.path.join(self.rec.dir, "translations.json")

    def _translation_status_path(self):
        return os.path.join(self.rec.dir, "translation_status.json")

    def _set_translation_status(self, line_id, status, error=""):
        persistence_error = ""
        try:
            _persist_translation_status_to_dir(
                self.rec.dir, line_id, status, error, lock=self._trans_lock
            )
        except (OSError, ValueError, TypeError) as exc:
            persistence_error = f"Could not persist translation status: {exc}"
            print(f"[translate] line {line_id}: {persistence_error}", flush=True)
        message = {"type": "line_translation_status", "id": line_id,
                   "status": "failed" if persistence_error else status}
        if error or persistence_error:
            message["error"] = persistence_error or error
        self.emit(message)

    def _schedule_translation(self, line_id, text, from_lang, to_lang):
        if not text or not text.strip():
            return
        with self._translation_future_lock:
            if line_id in self._translation_scheduled:
                return
            self._translation_scheduled.add(line_id)
        if self.translate_pool is None or (
            from_lang != "wu" and self.translator is None
        ) or (from_lang == "wu" and self.wu_translator is None):
            self._translation_scheduled.discard(line_id)
            self._set_translation_status(line_id, "unavailable",
                                         "Local translation model is unavailable.")
            return
        if not self._translation_capacity.acquire(blocking=False):
            self._translation_scheduled.discard(line_id)
            self._set_translation_status(line_id, "failed",
                                         "Translation queue is full; retry this caption later.")
            return
        self._set_translation_status(line_id, "pending")
        try:
            future = self.translate_pool.submit(
                self._translate_line, line_id, text, from_lang, to_lang
            )
        except RuntimeError as exc:
            self._translation_capacity.release()
            self._translation_scheduled.discard(line_id)
            self._set_translation_status(line_id, "failed",
                                         f"Translation queue is closed: {exc}")
            return
        with self._translation_future_lock:
            self._translation_futures.add(future)
            self._translation_future_ids[future] = line_id

        def finished(done):
            with self._translation_future_lock:
                self._translation_futures.discard(done)
                self._translation_future_ids.pop(done, None)
            self._translation_capacity.release()

        future.add_done_callback(finished)

    def _translate_line(self, line_id, text, from_lang="en", to_lang="hi"):
        try:
            if from_lang == "wu":
                out = self.wu_translator.translate_wu_to_mandarin(
                    text, topic=self._correction_topic()
                )
            else:
                out = self.translator.translate_text(text, from_lang, to_lang)
        except Exception as exc:
            from translation.adapter import AlreadyInTargetLanguage
            with self._translation_future_lock:
                if self._translation_closed.is_set():
                    return
                self._translation_scheduled.discard(line_id)
                if isinstance(exc, AlreadyInTargetLanguage):
                    self._set_translation_status(line_id, "not_needed", str(exc))
                else:
                    print(f"[translate] line {line_id} error: {exc}", flush=True)
                    self._set_translation_status(line_id, "failed", str(exc))
            return
        if not out:
            with self._translation_future_lock:
                if not self._translation_closed.is_set():
                    self._translation_scheduled.discard(line_id)
                    self._set_translation_status(line_id, "failed",
                                                 "Translation returned no text.")
            return
        with self._translation_future_lock:
            if self._translation_closed.is_set():
                return
            try:
                self._save_translation(line_id, out)
            except (OSError, ValueError, TypeError) as exc:
                self._translation_scheduled.discard(line_id)
                print(f"[translate] line {line_id} persistence error: {exc}", flush=True)
                self._set_translation_status(
                    line_id, "failed", f"Could not persist translation: {exc}"
                )
                return
            self._set_translation_status(line_id, "ready")

    def _save_translation(self, line_id, out):
        """Persist a finalized translation before notifying clients; existing map format stays readable."""
        if not out:
            return
        if not _persist_translation_to_dir(self.rec.dir, line_id, out):
            return
        self.emit({"type": "line_translation", "id": line_id, "text": out})

    def _drain_translation_pool(self):
        pool = self.translate_pool
        if pool is None:
            return
        with self._translation_future_lock:
            futures = set(self._translation_futures)
        if futures:
            wait(futures, timeout=self._translation_drain_timeout_s)
        with self._translation_future_lock:
            pending = set(self._translation_futures)
            pending_ids = {
                self._translation_future_ids[future]
                for future in pending if future in self._translation_future_ids
            }
            self._translation_closed.set()
        for line_id in pending_ids:
            self._set_translation_status(
                line_id, "cancelled",
                "Translation did not finish before recording stopped; retry is available.",
            )
            self._translation_scheduled.discard(line_id)
        for future in pending:
            future.cancel()
        pool.shutdown(wait=not pending, cancel_futures=True)

    def _ai_correct(self, line_id, ts, text, spans=None):
        # Cloud dialect model normalizes output text, which can still read
        # rough, so polish phrasing; for every other backend, fix phonetic typos as before.
        dialect = self.cfg["asr"].get("backend") == "aliyun_funasr"
        try:
            if dialect:
                fixed = self.corrector.polish_dialect(text, topic=self._correction_topic())
            else:
                fixed = self.corrector.correct(text, topic=self._correction_topic())
        except Exception:
            return
        if not fixed or fixed == text:
            return
        # push to the frontend to replace that line
        self.emit({"type": "line_update", "id": line_id, "text": fixed,
                   "highlight_spans": rematch_spans(fixed, spans)})
        # persist: record an edit so reloading the transcript shows the corrected/polished text
        try:
            rec = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "line_id": line_id,
                   "before": text, "after": fixed, "by": ("Dialect Polish" if dialect else "AI Correction"), "ts": ts}
            with open(os.path.join(self.rec.dir, "edits.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _on_status(self, msg):
        self.emit({"type": "notice", "msg": str(msg)})

    def _apply_merges(self):
        """When voiceprints determine "these two are actually the same person", also update the names already written in the document.

        Merging shifts all later ids down, so the custom-name mapping must move with them, or a renamed
        speaker would point at someone else after the merge.
        """
        for frm, to in self.spk.take_merges():
            old, new = self.name_of(frm), self.name_of(to)
            names = {}
            for k, v in self.names.items():
                if k == frm:
                    continue          # the merged-away one's custom name is discarded, following the one it merged into
                names[k - 1 if k > frm else k] = v
            self.names = names
            if self.last_speaker == frm:
                self.last_speaker = to
            elif self.last_speaker is not None and self.last_speaker > frm:
                self.last_speaker -= 1
            if self.word is not None and old != new:
                self.word.rename(old, new)
            self.emit({"type": "notice",
                       "msg": f"Voiceprints for '{old}' and '{new}' match; merged as the same speaker."})
            self.emit({"type": "renamed", "id": to, "old": old, "name": new})

    # ---------- miscellaneous ----------
    def name_of(self, sid):
        # manual rename > identity matched from the voiceprint library > default "Teacher/Student N"
        return self.names.get(sid) or self.spk.match_name(sid) or speaker_name(sid)

    def caption_speaker_name(self, sid, confidence):
        if self.names.get(sid):
            return self.names[sid]
        if not self.spk.enabled or confidence <= 0:
            return "Unknown speaker"
        return self.spk.match_name(sid) or speaker_name(sid)

    def rename(self, sid, name):
        old = self.name_of(sid)
        self.names[int(sid)] = name
        if self.word is not None:
            self.word.rename(old, name)   # also replace the names already written in the document
        self._persist_speaker_name(int(sid), name)   # persist, so reviewing after recording ends also shows the new name
        self._remember_voice(int(sid), name)   # save into this account's voiceprint library so the same person is recognized automatically next time
        return old

    def _persist_speaker_name(self, sid, name):
        """Write names changed during recording into speaker_names.json so they take effect uniformly by speaker_id after stop (the same file as REST rename)."""
        try:
            p = os.path.join(self.rec.dir, "speaker_names.json")
            names = {}
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    names = json.load(f)
            name = (name or "").strip()
            if name:
                names[str(sid)] = name
            else:
                names.pop(str(sid), None)
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(names, f, ensure_ascii=False, indent=2)
            os.replace(tmp, p)
        except Exception:
            traceback.print_exc()

    def _remember_voice(self, sid, name):
        """When a speaker is renamed during recording -> write their voiceprint center + name for this session into this account's private voiceprint library,
        so this account auto-uses this name next time it records the same voiceprint. Default names (Teacher/Student N) aren't stored."""
        name = (name or "").strip()
        if not name or name == speaker_name(sid):
            return
        try:
            emb = self.spk.centroid_of(sid)
            if emb is None:
                return
            import voiceprint
            root = os.path.normpath(os.path.join(HERE, self.cfg["server"]["records_dir"]))
            voiceprint.upsert_voice(root, name, emb, key=self.user_key)
            # refresh this session's matching library so newly appearing speakers with the same voiceprint are recognized instantly too
            self.spk.set_library(voiceprint.load_library(root, self.user_key), self.spk.vp_threshold)
        except Exception:
            traceback.print_exc()

    def _caption_count(self, key, amount=1):
        with self._caption_metrics_lock:
            self._caption_metrics[key] += amount

    def _caption_drop(self, stage, reason):
        with self._caption_metrics_lock:
            reasons = self._caption_metrics[stage]
            reasons[reason] = reasons.get(reason, 0) + 1

    def _record_client_delivery(self, delivered, reason):
        if delivered:
            self._caption_count("client_delivered_captions")
        else:
            self._caption_drop("client_delivery_drops", reason)

    def caption_pipeline_snapshot(self):
        with self._caption_metrics_lock:
            metrics = {
                key: dict(value) if isinstance(value, dict) else value
                for key, value in self._caption_metrics.items()
            }
        stream = self.sasr.diagnostics_snapshot() if self.sasr else self._last_stream_diagnostics
        return {
            "provider": dict(stream.get("provider", {})),
            "stream": dict(stream.get("stream", {})),
            "recovery_audio": dict(stream.get("recovery_audio", {})),
            "normalization": {
                "inputs": metrics["normalization_inputs"],
                "captions": metrics["normalized_captions"],
                "dropped_by_reason": metrics["normalization_drops"],
            },
            "persistence": {
                "attempted": metrics["persistence_attempts"],
                "persisted": metrics["persisted_captions"],
                "failed": metrics["persistence_failures"],
            },
            "client_delivery": {
                "attempted": metrics["client_delivery_attempts"],
                "delivered": metrics["client_delivered_captions"],
                "dropped_by_reason": metrics["client_delivery_drops"],
            },
        }

    def status(self):
        src = self.sasr or self.seg
        cloud_status = (self.sasr.provider.status(self.sasr.session_id)
                        if self.streaming and getattr(self.sasr.provider, "name", "") == "deepgram"
                        else None)
        return {
            "type": "status",
            "running": self.running,
            "paused": self.paused,
            "elapsed": round(time.time() - self.t0, 1),
            "level": round(getattr(self.cap, "level", 0.0), 3),
            "speech": round(src.speech_prob, 2),
            "speaking": src.speaking,
            "backlog": src.backlog if self.streaming else self.asr.backlog,
            "asr_overload_drops": self.asr.overloaded,
            "asr_device": getattr(self.asr.backend, "device", None),
            "asr_compute_type": getattr(self.asr.backend, "compute_type", None),
            "active_provider": self.active_provider,
            "asr_mode": self.asr_mode,
            "connection_health": ("unavailable" if cloud_status
                                  and cloud_status["state"] in ("failed", "closed")
                                  else cloud_status["state"] if cloud_status else "local"),
            "provider_state": cloud_status["state"] if cloud_status else None,
            "provider_error": cloud_status["error"] if cloud_status else self.provider_error,
            "fallback_status": self.fallback_status,
            "fallback_notice": self.fallback_notice,
            "caption_pipeline": self.caption_pipeline_snapshot(),
            "rtf": round(src.rtf if self.streaming else self.asr.rtf, 2),
            "streaming": self.streaming,
            "lines": self.rec.n,
            "overflow": getattr(self.cap, "overflow_count", 0),
            "audio_capture": {
                "source_sample_rate_hz": self.dev_info.get(
                    "client_sample_rate_hz", self.dev_info.get("src_sr")),
                "source_channels": self.dev_info.get(
                    "client_channels", self.dev_info.get("channels")),
                "output_sample_rate_hz": self.dev_info.get("output_sample_rate_hz", audio_mod.TARGET_SR),
                "output_channels": self.dev_info.get("output_channels", 1),
                "input_samples": getattr(self.cap, "input_samples", 0),
                "output_samples": getattr(self.cap, "output_samples", 0),
                "frames_enqueued": getattr(self.cap, "frames_enqueued", 0),
                "overflow_frames": getattr(self.cap, "overflow_count", 0),
                "dropped_samples": getattr(self.cap, "dropped_samples", 0),
                "input_peak": round(getattr(self.cap, "input_peak", 0.0), 4),
                "clipped_samples": getattr(self.cap, "clipped_samples", 0),
            },
            "vad_audio": ({
                "input_samples": self.seg.input_samples,
                "emitted_samples": self.seg.emitted_samples,
                "rejected_samples": self.seg.rejected_samples,
                "trimmed_samples": self.seg.trimmed_samples,
            } if self.seg is not None else None),
            "word": self.word.status() if self.word is not None else None,
            "speakers": [{"id": s["id"], "name": self.name_of(s["id"]),
                          "seconds": s["seconds"], "utterances": s["utterances"]}
                         for s in self.spk.stats()],
            "dir": self.rec.dir,
        }


class App:
    def __init__(self):
        self.cfg = load_config()
        # each client (cid) gets its own independent session, isolated from others. Keyed by cid (not ws) so that
        # reconnection can recover: when the WS drops, don't end immediately, enter a grace period; a reconnect with the same cid keeps recording, losing no transcript.
        #   self.sessions[cid] = {"s": Session, "ws": ws or None, "detached_at": float or None}
        self._open_ws = weakref.WeakSet()   # every live socket (/ws and /ws_meeting), closed on shutdown
        self.sessions = {}
        self._academic_job = None
        self._study_jobs = {}
        self._translation_retry_slots = asyncio.Semaphore(1)
        self._translation_retry_inflight = set()
        self._caption_sockets = {}
        self.cid_user = {}        # {cid: voiceprint-library account id} -- computed from the token at connect time, used when recording starts / renaming
        self.cid_admin = {}       # {cid: bool} -- whether this connection's account is an admin; computed at connect (handle_cmd has no request in scope)
        self.max_sessions = int(self.cfg["server"].get("max_sessions", 8))
        # How long a session survives with no WebSocket attached. Leaving the recording page (going back
        # to the dashboard, switching apps) drops the socket, and 90s was short enough that the class was
        # quietly wrapped up before the user could return to it.
        self.detach_grace = int(self.cfg["server"].get("detach_grace_s", 900))
        # A browser-mic session whose socket stays open but stops sending audio (the phone backgrounded the
        # tab, the mic was revoked) used to run on silently -- one class sat "recording" for half an hour
        # after the audio died, inflating its length and holding a slot. Wrap it up instead.
        self.silent_stop = int(self.cfg["server"].get("silent_stop_s", 600))
        self.loop = None
        self.token = self._load_token()
        records_dir = os.path.normpath(
            os.path.join(HERE, self.cfg["server"]["records_dir"]))
        self.lib = Library(records_dir)
        self.accounts = Accounts(records_dir)
        self._fails = {}          # {source IP: {n, until, first}} token brute-force protection
        self._reg_codes = {}      # {email: {code, exp, tries, sent}} registration email verification codes
        self._reg_ip = {}         # {ip: [send timestamps]} per-IP throttle for the code-send endpoint (anti mail-bomb)
        self.access_log_path = os.path.join(
            os.path.normpath(os.path.join(HERE, self.cfg["server"]["records_dir"])), "access.log")
        # when exposed to the public internet, keep everything behind the token (not even the page itself is served),
        # a scanner only sees 401 and can't tell what's running here
        self.public_mode = bool(self.cfg["server"].get("public", False))

    def _load_token(self):
        """The service listens on the LAN, so it needs a gatekeeper. Auto-generated on first startup, fixed thereafter."""
        if not self.cfg["server"].get("require_token", True):
            return ""
        if os.path.exists(TOKEN_FILE):
            with open(TOKEN_FILE, encoding="utf-8") as f:
                t = f.read().strip()
            if t:
                return t
        import secrets
        t = secrets.token_urlsafe(9)
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            f.write(t)
        return t

    async def _safe_send(self, ws, data, on_result=None):
        try:
            await ws.send_str(data)
        except Exception:
            if on_result:
                on_result(False, "send_failed")
        else:
            if on_result:
                on_result(True, "")

    def _send_soon(self, ws, msg, on_result=None):
        """Send a message to a connection from any thread (thread-safe). Recognition runs in worker threads and uses this to get back to the main loop."""
        if self.loop is None or ws is None or ws.closed:
            if on_result:
                on_result(False, "socket_unavailable")
            return
        data = json.dumps(msg, ensure_ascii=False)
        try:
            self.loop.call_soon_threadsafe(
                lambda: asyncio.ensure_future(self._safe_send(ws, data, on_result)))
        except RuntimeError:
            if on_result:
                on_result(False, "event_loop_unavailable")

    def _emit_to_cid(self, cid):
        """Build an emit for a cid -- dynamically fetch the ws currently bound to that session (swapped to a new ws after reconnect).
        During the disconnect grace period ws is None and messages are dropped (the transcript still persists, resuming on reconnect)."""
        def emit(msg):
            ent = self.sessions.get(cid)
            session = ent.get("s") if ent else None
            is_caption = msg.get("type") == "line"
            if ent and ent.get("ws") is not None:
                callback = (
                    (lambda delivered, reason: session._record_client_delivery(delivered, reason))
                    if is_caption and session is not None else None
                )
                self._send_soon(ent["ws"], msg, on_result=callback)
            elif is_caption and session is not None:
                session._record_client_delivery(False, "disconnected")
            elif ent is None and msg.get("type") == "error":
                connection = self._caption_sockets.get(cid)
                if connection:
                    self._send_soon(connection[0], msg)
        return emit

    # ---------- Meeting translator (isolated, cloud) ----------
    async def meeting_ws(self, request):
        import meeting
        user_key = self._req_user_key(request)
        if not user_key:
            return web.json_response({"error": "Authentication is required for cloud meeting translation."},
                                     status=401)
        from privacy import consent as privacy_consent
        return await meeting.meeting_ws(
            request, check_token=self.check_token, user_key=user_key,
            has_cloud_consent=lambda: (
                user_key == "owner" or privacy_consent.has_consent(user_key, "third_party")
            ),
            make_ds=lambda: DeepSeek(self.cfg), on_open=self._open_ws.add,
        )

    async def api_meeting_minutes(self, request):
        import meeting
        return await meeting.meeting_minutes_http(
            request, make_ds=lambda: DeepSeek(self.cfg), check_token=self.check_token)

    async def api_meeting_slides(self, request):
        import meeting
        return await meeting.meeting_slides_http(request, check_token=self.check_token)

    # ---------- Per-account meeting file library (upload files/videos, open them in the slide box) ----------
    def _meeting_files_dir(self, request):
        d = os.path.join(self._records_root(), "meeting_files", self._owner_id(request))
        os.makedirs(d, exist_ok=True)
        return d

    async def api_meeting_files(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        return web.json_response({"files": self._read_account_json(request, "meeting_files", []) or []})

    async def api_meeting_file_upload(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        import asyncio
        dest = None
        sync = False
        try:
            reader = await request.multipart()
            name, ext, fid, size = "file", "", secrets.token_hex(8), 0
            d = self._meeting_files_dir(request)
            field = await reader.next()
            while field is not None:
                if field.name == "sync":
                    sync = (await field.text()).strip() in ("1", "true", "on", "yes")
                elif field.name == "file":
                    name = field.filename or "file"
                    ext = os.path.splitext(name)[1].lower()
                    dest = os.path.join(d, fid + ext)
                    # Stream the upload to disk in 1 MB chunks -- never buffer a whole (possibly GB-sized)
                    # video in RAM, which was making large-video imports very slow / fail.
                    with open(dest, "wb") as f:
                        while True:
                            chunk = await field.read_chunk(1024 * 1024)
                            if not chunk:
                                break
                            f.write(chunk)
                            size += len(chunk)
                field = await reader.next()
            if dest is None:
                return web.json_response({"error": "No file uploaded"}, status=400)
        except Exception:
            if dest:
                try: os.remove(dest)
                except Exception: pass
            return web.json_response({"error": "Upload failed"}, status=400)
        if size == 0:
            try: os.remove(dest)
            except Exception: pass
            return web.json_response({"error": "File is empty"}, status=400)
        files = self._read_account_json(request, "meeting_files", []) or []
        meta = {"id": fid, "name": name, "ext": ext, "size": size, "created": int(time.time() * 1000)}
        files.insert(0, meta)
        self._write_account_json(request, "meeting_files", files[:300])
        # Pre-transcode non-web-native video (.mov from Mac/iPhone, .avi, .mkv, ...) in the background, so it's
        # already an MP4 by the time the user double-clicks -- no slow blocking remux on first playback.
        if ext in (".mov", ".qt", ".avi", ".mkv", ".wmv", ".flv", ".3gp", ".ts", ".mpg", ".mpeg"):
            asyncio.create_task(self._ensure_meeting_mp4(dest, os.path.join(d, fid + ".mp4"), fid))
        # opt-in: also put this file in the class library (and index it for the knowledge base)
        if sync:
            try:
                import shutil
                cd = self._class_files_dir(request)
                cfid = secrets.token_hex(8)
                cpath = os.path.join(cd, cfid + ext)
                shutil.copyfile(dest, cpath)
                await self._store_class_file(request, name, ext, cpath, size)
                meta["synced"] = True
            except Exception:
                meta["synced"] = False
        return web.json_response(meta)

    async def _ensure_meeting_mp4(self, src, mp4, fid):
        """Remux a non-web-native video to a cached MP4, guarded by a per-file lock so the background (upload)
        and on-demand (GET) paths never transcode the same file twice."""
        import asyncio
        import meeting
        locks = getattr(self, "_remux_locks", None)
        if locks is None:
            locks = self._remux_locks = {}
        async with locks.setdefault(fid, asyncio.Lock()):
            if os.path.isfile(mp4):
                return True
            return bool(await meeting.remux_to_mp4(src, mp4))

    async def api_meeting_file_get(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        fid = request.match_info.get("id", "")
        files = self._read_account_json(request, "meeting_files", []) or []
        meta = next((f for f in files if f.get("id") == fid), None)
        if not meta:
            return web.json_response({"error": "File does not exist"}, status=404)
        d = self._meeting_files_dir(request)
        path = os.path.join(d, fid + meta["ext"])
        if not os.path.isfile(path):
            return web.json_response({"error": "File does not exist"}, status=404)
        ext = meta["ext"]
        if ext in (".ppt", ".pptx", ".odp", ".key"):
            pdf = os.path.join(d, fid + ".pdf")
            if not os.path.isfile(pdf):
                import meeting
                if not await meeting.convert_to_pdf(path, d):
                    return web.json_response({"error": "Conversion failed (LibreOffice not installed or file corrupted)"}, status=500)
            return web.FileResponse(pdf, headers={"Content-Type": "application/pdf"})
        # Non-web-native video containers (QuickTime .mov, .avi, .mkv, ...) don't play in Chrome/Edge;
        # remux them to MP4 (cached) so the browser can play them.
        if ext in (".mov", ".qt", ".avi", ".mkv", ".wmv", ".flv", ".3gp", ".ts", ".mpg", ".mpeg"):
            mp4 = os.path.join(d, fid + ".mp4")
            if not os.path.isfile(mp4):
                # Usually already done by the background transcode kicked off at upload; otherwise do it now
                # (the shared per-file lock means we wait for the background one rather than transcoding twice).
                if not await self._ensure_meeting_mp4(path, mp4, fid):
                    return web.json_response({"error": "Video transcoding failed; please convert to MP4 directly"}, status=500)
            return web.FileResponse(mp4, headers={"Content-Type": "video/mp4"})
        return web.FileResponse(path)

    async def api_meeting_file_delete(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        fid = request.match_info.get("id", "")
        files = self._read_account_json(request, "meeting_files", []) or []
        meta = next((f for f in files if f.get("id") == fid), None)
        if meta:
            d = self._meeting_files_dir(request)
            for p in (os.path.join(d, fid + meta["ext"]), os.path.join(d, fid + ".pdf"), os.path.join(d, fid + ".mp4")):
                try:
                    if os.path.isfile(p):
                        os.remove(p)
                except Exception:
                    pass
        self._write_account_json(request, "meeting_files", [f for f in files if f.get("id") != fid])
        return web.json_response({"ok": True})

    # ---------- class file library (course material) + its hidden knowledge index ----------
    def _class_files_dir(self, request):
        import class_files
        return class_files.files_dir(self._records_root(), self._owner_id(request))

    def _index_class_file(self, request, fid, name, ext, path):
        """Extract text and build the hidden knowledge index for one file (runs off the event loop)."""
        import class_files
        d = self._class_files_dir(request)
        text = class_files.extract_text(path, ext)
        if not class_files.save_text(d, fid, text):
            return False
        idx = class_files.lexical_index(name, text)
        if not idx:
            return False
        m = self._read_account_json(request, "class_files_index", {}) or {}
        m[fid] = idx
        self._write_account_json(request, "class_files_index", m)
        return True

    def _recording_reference_terms(self, request, session):
        """Attach bounded local vocabulary from this account's course-matched files and saved syllabus."""
        import class_files

        context = " ".join(
            [session.title or "", session.course_name or ""]
            + [tag for tag in (session.subjects or []) if isinstance(tag, str)]
        )
        terms = []
        try:
            files = self._read_account_json(request, "class_files", []) or []
            indexes = self._read_account_json(request, "class_files_index", {}) or {}
            terms.extend(class_files.contextual_keyterms(context, indexes, files))
        except Exception as exc:
            print(f"[terms] Uploaded material vocabulary unavailable ({type(exc).__name__}).", flush=True)

        try:
            from syllabus import load_syllabus
            from course_grounding import syllabus_text

            names = [session.course_name, session.title] + list(session.subjects or [])
            seen_names = set()
            for name in names:
                name = str(name or "").strip()
                if not name or name.casefold() in seen_names:
                    continue
                seen_names.add(name.casefold())
                syllabus = load_syllabus(self._records_root(), name)
                if syllabus:
                    terms.extend(class_files.extract_keyterms(name, syllabus_text(syllabus)))
        except Exception as exc:
            print(f"[terms] Saved syllabus vocabulary unavailable ({type(exc).__name__}).", flush=True)

        unique, seen = [], set()
        for term in terms:
            clean = " ".join(str(term).split())
            if clean and clean.casefold() not in seen:
                seen.add(clean.casefold())
                unique.append(clean)
                if len(unique) >= 120:
                    break
        session.cfg["asr"]["_material_keyterms"] = unique
        if unique:
            print(f"[terms] Attached {len(unique)} course-reference terms for ASR biasing and highlighting.", flush=True)

    async def _store_class_file(self, request, name, ext, src_path, size):
        """Register an already-stored file into the class library + kick off indexing. Returns its meta."""
        files = self._read_account_json(request, "class_files", []) or []
        meta = {"id": os.path.basename(src_path).split(".")[0], "name": name, "ext": ext,
                "size": size, "created": int(time.time() * 1000)}
        files.insert(0, meta)
        self._write_account_json(request, "class_files", files[:300])
        import class_files as _cf
        if ext.lower() in _cf.INDEXABLE:
            async def _idx():
                try:
                    await asyncio.get_running_loop().run_in_executor(
                        None, self._index_class_file, request, meta["id"], name, ext, src_path)
                except Exception:
                    pass
            asyncio.create_task(_idx())
        return meta

    async def api_class_files(self, request):
        """The user-visible library listing -- deliberately never includes the hidden knowledge index."""
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        return web.json_response({"files": self._read_account_json(request, "class_files", []) or []})

    async def api_class_file_upload(self, request):
        """Upload course material. Field `sync=1` also copies it into the meeting file library."""
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        dest = None
        sync = False
        try:
            reader = await request.multipart()
            name, ext, fid, size = "file", "", secrets.token_hex(8), 0
            d = self._class_files_dir(request)
            field = await reader.next()
            while field is not None:
                if field.name == "sync":
                    sync = (await field.text()).strip() in ("1", "true", "on", "yes")
                elif field.name == "file":
                    name = field.filename or "file"
                    ext = os.path.splitext(name)[1].lower()
                    dest = os.path.join(d, fid + ext)
                    with open(dest, "wb") as f:
                        while True:
                            chunk = await field.read_chunk(1024 * 1024)
                            if not chunk:
                                break
                            f.write(chunk)
                            size += len(chunk)
                field = await reader.next()
            if dest is None:
                return web.json_response({"error": "No file uploaded"}, status=400)
        except Exception:
            if dest:
                try: os.remove(dest)
                except Exception: pass
            return web.json_response({"error": "Upload failed"}, status=400)
        if size == 0:
            try: os.remove(dest)
            except Exception: pass
            return web.json_response({"error": "File is empty"}, status=400)
        meta = await self._store_class_file(request, name, ext, dest, size)
        if sync:
            try:
                import shutil
                md = self._meeting_files_dir(request)
                mfid = secrets.token_hex(8)
                shutil.copyfile(dest, os.path.join(md, mfid + ext))
                mfiles = self._read_account_json(request, "meeting_files", []) or []
                mfiles.insert(0, {"id": mfid, "name": name, "ext": ext, "size": size,
                                  "created": int(time.time() * 1000)})
                self._write_account_json(request, "meeting_files", mfiles[:300])
                meta["synced"] = True
            except Exception:
                meta["synced"] = False
        return web.json_response(meta)

    async def api_class_file_get(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        fid = request.match_info.get("id", "")
        files = self._read_account_json(request, "class_files", []) or []
        meta = next((f for f in files if f.get("id") == fid), None)
        if not meta:
            return web.json_response({"error": "File does not exist"}, status=404)
        d = self._class_files_dir(request)
        path = os.path.join(d, fid + meta["ext"])
        if not os.path.isfile(path):
            return web.json_response({"error": "File does not exist"}, status=404)
        if meta["ext"] in (".ppt", ".pptx", ".odp", ".key", ".doc", ".docx"):
            pdf = os.path.join(d, fid + ".pdf")
            if not os.path.isfile(pdf):
                import meeting
                if not await meeting.convert_to_pdf(path, d):
                    return web.FileResponse(path)
            return web.FileResponse(pdf, headers={"Content-Type": "application/pdf"})
        return web.FileResponse(path)

    async def api_class_file_delete(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        fid = request.match_info.get("id", "")
        files = self._read_account_json(request, "class_files", []) or []
        meta = next((f for f in files if f.get("id") == fid), None)
        if not meta:
            # not this account's file (or already gone) -- same answer either way, never touch another owner's
            return web.json_response({"error": "File does not exist"}, status=404)
        if meta:
            d = self._class_files_dir(request)
            import class_files as _cf
            for p in (os.path.join(d, fid + meta["ext"]), os.path.join(d, fid + ".pdf"),
                      _cf.text_path(d, fid)):
                try:
                    if os.path.isfile(p):
                        os.remove(p)
                except Exception:
                    pass
        self._write_account_json(request, "class_files", [f for f in files if f.get("id") != fid])
        idx = self._read_account_json(request, "class_files_index", {}) or {}
        if fid in idx:
            idx.pop(fid, None)
            self._write_account_json(request, "class_files_index", idx)
        return web.json_response({"ok": True})

    async def api_meeting_history(self, request):
        """List this account's saved meetings (only for logged-in users; anonymous keeps history in the browser)."""
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        return web.json_response({"sessions": self._read_account_json(request, "meeting_history", []) or []})

    async def api_meeting_history_save(self, request):
        """Upsert one or more meeting sessions into this account's history. Bulk is used to inherit a
        browser's local (anonymous) history right after login."""
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        try:
            body = await request.json()
            incoming = body.get("sessions")
            if incoming is None and body.get("session"):
                incoming = [body["session"]]
            incoming = list(incoming or [])
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        import meeting
        existing = self._read_account_json(request, "meeting_history", []) or []
        merged = meeting.merge_sessions(existing, incoming)
        self._write_account_json(request, "meeting_history", merged)
        return web.json_response({"ok": True, "sessions": merged})

    async def api_meeting_history_delete(self, request):
        if not self._req_user_key(request):
            return web.json_response({"error": "Not authenticated"}, status=401)
        sid = request.match_info.get("id")
        existing = self._read_account_json(request, "meeting_history", []) or []
        self._write_account_json(request, "meeting_history", [s for s in existing if s.get("id") != sid])
        return web.json_response({"ok": True})

    # ---------- WebSocket ----------
    async def ws_handler(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        # cid: client id (the frontend stores it in localStorage). Used to recover one's own session on reconnect.
        cid = request.query.get("cid") or secrets.token_urlsafe(6)
        user_key = self._user_key_for_token(self._req_token(request))
        ent = self.sessions.get(cid)
        current = self._caption_sockets.get(cid)
        if ((ent and ent.get("user_key") != user_key)
                or (current and current[1] != user_key)):
            return web.json_response({"error": "This caption connection belongs to another account"}, status=403)
        if ent and ent.get("starting"):
            return web.json_response({"error": "The caption session is still starting; retry shortly"}, status=409)
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=8 * 1024 * 1024)
        if not ws.can_prepare(request).ok:
            return web.json_response({"error": "Expected a WebSocket upgrade"}, status=400)
        # which account this connection belongs to -> decides which private voiceprint library to use/write (needed for starting recording and renaming mid-recording)
        self.cid_user[cid] = user_key
        self.cid_admin[cid] = self.is_admin(request)   # remember admin status here; handle_cmd has no request
        self._caption_sockets[cid] = (ws, user_key)
        await ws.prepare(request)
        self._open_ws.add(ws)

        # another connection with the same cid is still recording (dropped within the grace period) -> recover: attach the session to this new connection
        resumed = False
        ent = self.sessions.get(cid)
        if ent and ent.get("s") is not None and ent["s"].running:
            ent["ws"] = ws
            ent["detached_at"] = None
            resumed = True

        await ws.send_str(json.dumps({
            "type": "hello",
            "devices": audio_mod.list_devices(),
            "default_device": audio_mod.pick_default_device(),
            "config": {section: {key: self.cfg.get(section, {}).get(key) for key in keys}
                       for section, keys in {"asr": ("backend", "model", "streaming"),
                                             "vad": ("threshold",), "paragraph": ("new_para_gap_ms",)}.items()},
            "running": resumed,
            "resumed": resumed,
            "sid": os.path.basename(ent["s"].rec.dir) if resumed else None,
        }, ensure_ascii=False))

        try:
            async for msg in ws:
                if self._caption_sockets.get(cid) != (ws, user_key):
                    break
                if msg.type == WSMsgType.BINARY:
                    # mic audio pushed from the web page (16k mono Int16) -> fed into this cid's session
                    ent = self.sessions.get(cid)
                    cap = getattr(ent["s"], "cap", None) if ent else None
                    if isinstance(cap, audio_mod.BrowserCapture):
                        cap.push_pcm(msg.data)
                        ent["last_audio"] = time.time()   # watched by the ticker: silence means the mic died
                    continue
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    await self.handle_cmd(json.loads(msg.data), ws, cid, request=request)
                except Exception as e:
                    traceback.print_exc()
                    await ws.send_str(json.dumps(
                        {"type": "error", "msg": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        finally:
            # connection dropped: **don't end immediately**. If recording, enter a grace period (detach); a reconnect with the same cid recovers it;
            # when the grace period expires, the ticker wraps up and persists. If not recording, just clean it up.
            ent = self.sessions.get(cid)
            if ent and ent["ws"] is ws:
                if ent.get("s") is not None and ent["s"].running:
                    ent["ws"] = None
                    ent["detached_at"] = time.time()
                else:
                    # not recording (or still just a reserved slot) -> free it
                    self.sessions.pop(cid, None)
                # drop this connection's cid-scoped lookups so they don't accumulate forever
                # (clients that reconnect with a fresh cid would otherwise leak an entry each time);
                # a reconnect with the same cid re-populates them at connect. Guarded by "ws is ws"
                # so a reconnect that already took over this cid keeps its own entries.
            if self._caption_sockets.get(cid) == (ws, user_key):
                self._caption_sockets.pop(cid, None)
                self.cid_user.pop(cid, None)
                self.cid_admin.pop(cid, None)
        return ws

    async def handle_cmd(self, m, ws, cid, request=None):
        cmd = m.get("cmd")
        emit = self._emit_to_cid(cid)            # send only to this cid's current connection
        ent = self.sessions.get(cid)
        sess = ent["s"] if ent else None         # this client's own session
        if ent and ent.get("stopping"):
            return

        if cmd == "devices":
            await ws.send_str(json.dumps(
                {"type": "devices", "devices": audio_mod.list_devices()}, ensure_ascii=False))

        elif cmd == "start":
            if sess and sess.running:
                return

            user_key = self.cid_user.get(cid)
            # DPDP Rule 3 Notice & Consent enforcement: user cannot record without consent
            from privacy import consent as privacy_consent, children as privacy_children
            if user_key and user_key != "owner":
                if not privacy_consent.has_consent(user_key, "recording"):
                    emit({"type": "error",
                          "msg": "Consent required: Please accept the DPDP Privacy Notice before starting classroom recording."})
                    return
                # DPDP Section 9 Child protection: minors require verified guardian consent
                if not privacy_children.is_guardian_verified(user_key):
                    emit({"type": "error",
                          "msg": "Guardian consent required: Learners under 18 require verified parental/guardian consent under DPDP Act."})
                    return
            requested_backend = (m.get("backend") or self.cfg.get("asr", {}).get("mode")
                                 or self.cfg.get("asr", {}).get("backend", "whisper"))
            if not isinstance(requested_backend, str):
                requested_backend = "auto"
            requested_backend = {"automatic": "auto", "cloud": "deepgram", "offline": "whisper"}.get(
                requested_backend, requested_backend)
            cloud_authorized = m.get("cloud_authorized") is True
            cloud_consent = (not user_key or user_key == "owner"
                             or privacy_consent.has_consent(user_key, "third_party"))
            if requested_backend == "deepgram":
                if not cloud_authorized:
                    emit({"type": "error",
                          "msg": "Select the cloud-processing authorization before sending classroom audio to Deepgram."})
                    return
                if not cloud_consent:
                    emit({"type": "error",
                          "msg": "External cloud processing consent is required in Privacy settings before using Deepgram."})
                    return

            # protect the server: cap concurrent sessions. Count both running sessions AND ones still
            # loading ("starting"), then reserve THIS slot synchronously below. Without the reservation,
            # many concurrent starts all read below the cap during the awaited model load (s.start) and
            # blow past max_sessions -- the guard would fail exactly when it matters most.
            running = sum(1 for e in self.sessions.values()
                          if e.get("starting") or e.get("stopping") or (e.get("s") is not None and e["s"].running))
            if running >= self.max_sessions:
                emit({"type": "error",
                      "msg": f"Server busy ({running} active transcription sessions running). Please try again later."})
                return
            # reserve the slot now (synchronously, before any await) so the count above already includes us
            self.sessions[cid] = {"s": None, "ws": ws, "detached_at": None, "starting": True,
                                  "last_audio": time.time(), "user_key": user_key}
            # each session reads its own config copy, avoiding parameter clobbering when classes start concurrently
            cfg = load_config()
            # Biometric voiceprint consent: off by default; requires explicit opt-in
            has_voiceprint_consent = False
            if user_key and user_key != "owner":
                has_voiceprint_consent = privacy_consent.has_consent(user_key, "voiceprint")
            elif user_key == "owner":
                has_voiceprint_consent = bool(cfg.get("speaker", {}).get("enabled", False))
            if not has_voiceprint_consent:
                cfg["speaker"]["enabled"] = False

            # Data minimisation: store audio only if teacher explicitly enabled it
            teacher_save_audio = bool(m.get("save_audio", cfg.get("audio", {}).get("save_audio", False)))
            if not teacher_save_audio:
                cfg["server"]["save_wav"] = False
            for k in ("backend", "streaming", "model", "cpu_threads", "beam_size"):
                if m.get(k) is not None:
                    if k == "model" and m[k] == m.get("backend"):
                        continue
                    cfg["asr"][k] = m[k]
            # Resolve the requested mode before starting any provider. Automatic never
            # opens a cloud connection without both per-recording and account consent.
            requested_backend = m.get("backend") or requested_backend
            if not isinstance(requested_backend, str):
                requested_backend = "auto"
            requested_backend = {"automatic": "auto", "cloud": "deepgram", "offline": "whisper"}.get(
                requested_backend, requested_backend)
            try:
                translation_pair = resolve_translation_pair(m)
                configure_whisper_language(cfg["asr"], m)
            except (TranslationLanguageError, ValueError) as exc:
                self.sessions.pop(cid, None)
                emit({"type": "error", "msg": str(exc)})
                return
            mode = "auto" if requested_backend == "auto" else (
                "cloud" if requested_backend == "deepgram" else "offline")
            auto_local_reason = ""
            b = requested_backend
            if mode == "auto":
                b, cfg["asr"]["automatic_fallback"], auto_local_reason = (
                    resolve_automatic_backend(cfg, cloud_authorized, cloud_consent)
                )
            elif mode == "cloud":
                b = "deepgram"
                cfg["asr"]["_deepgram_authorized"] = True
                from asr.providers.deepgram import DeepgramProvider
                availability_error = DeepgramProvider(cfg).unavailable()
                if availability_error:
                    self.sessions.pop(cid, None)
                    emit({"type": "error", "msg": availability_error})
                    return
            elif b not in ("whisper", "deepgram"):
                b = "whisper"
            cfg["asr"]["mode"] = mode
            cfg["asr"]["auto_local_reason"] = auto_local_reason
            cfg["asr"]["backend"] = b
            if b == "whisper":
                cfg["asr"]["streaming"] = False
            elif b == "deepgram":
                cfg["asr"]["streaming"] = True
            # overlapping-speech separation works per VAD segment, so it can't ride the continuous streaming path.
            # When it's on, keep the user's chosen model but run it in its offline whole-sentence form (same model,
            # segment-by-segment) -- so any model, including the cloud ones, can be used with separation.
            if m.get("separate_multi"):
                if mode == "cloud":
                    self.sessions.pop(cid, None)
                    emit({"type": "error", "msg": "Speaker separation requires offline transcription; choose Automatic or Offline mode."})
                    return
                if mode == "auto":
                    cfg["asr"]["automatic_fallback"] = False
                    cfg["asr"]["backend"] = b = "whisper"
                    cfg["asr"]["_deepgram_authorized"] = False
                    cfg["asr"]["auto_local_reason"] = (
                        "Automatic mode is using offline transcription because speaker separation requires local audio."
                    )
                cfg["asr"]["force_offline"] = True
                cfg["asr"]["streaming"] = False
            if m.get("new_para_gap_ms") is not None:
                cfg["paragraph"]["new_para_gap_ms"] = int(m["new_para_gap_ms"])
            # pickup sensitivity: varies with environment and distance, so tune this on site
            for k in ("threshold", "exit_threshold", "min_speech_ms"):
                if (m.get("vad") or {}).get(k) is not None:
                    cfg["vad"][k] = m["vad"][k]

            emit({"type": "notice", "msg": "Loading recognition model..."})
            # resume can only append to your own sessions: someone else's append_sid is ignored, falling back to a new session.
            user_key = self.cid_user.get(cid)
            append_sid = m.get("append_sid")
            if append_sid:
                owner = self._session_owner(append_sid)
                if owner is not None and user_key != "owner" and owner != self._to_owner_id(user_key):
                    emit({"type": "notice", "msg": "This session does not belong to the current account; created a new recording session."})
                    append_sid = None
            if append_sid:
                # The class may still be open on another device -- recording started on a tablet and picked
                # up on a laptop. Two sessions writing the same transcript and wav would interleave, so close
                # that one cleanly first and take the class over here.
                _target = os.path.basename(append_sid)
                for _ocid, _ent in list(self.sessions.items()):
                    _so = _ent.get("s")
                    if _ocid == cid or _so is None or not getattr(_so, "running", False):
                        continue
                    if os.path.basename(getattr(getattr(_so, "rec", None), "dir", "") or "") != _target:
                        continue
                    print(f"[takeover] {_target} is still recording on cid={_ocid}; closing before takeover", flush=True)
                    self.sessions.pop(_ocid, None)
                    try:
                        await asyncio.get_running_loop().run_in_executor(None, _so.stop)
                    except Exception:
                        traceback.print_exc()
                    emit({"type": "notice", "msg": "This session was active on another device; took over and continuing recording."})
                    break
            s = Session(cfg, self.loop, emit,
                        title=m.get("title"), device=m.get("device"),
                        loopback=bool(m.get("loopback")),
                        to_word=bool(m.get("to_word")),
                        word_doc=m.get("word_doc") or "active",
                        append_sid=append_sid, user_key=user_key)
            client_sample_rate = m.get("capture_sample_rate_hz")
            client_channels = m.get("capture_channel_count")
            if (type(client_sample_rate) is int and 8000 <= client_sample_rate <= 192000
                    and type(client_channels) is int and 1 <= client_channels <= 8):
                s.client_audio_format = {
                    "client_sample_rate_hz": client_sample_rate,
                    "client_channels": client_channels,
                }
            s.user_key = user_key                       # this recording's owning account -> private voiceprint library + data isolation
            # Started from a timetable entry: remember which lesson day it belongs to, so recording a class
            # early still files under that class rather than under the day it happened to be recorded.
            _fd = str(m.get("for_date") or "").strip()
            s.for_date = _fd if re.fullmatch(r"\d{4}-\d{2}-\d{2}", _fd) else None
            s.only_key = bool(m.get("only_key"))
            s.ai_correct = bool(m.get("ai_correct"))    # AI real-time correction toggle
            s.smart_seg = bool(m.get("smart_seg"))      # AI smart segmentation toggle
            s.separate_multi = bool(m.get("separate_multi"))  # opt-in overlapping-speech separation (experimental)
            # Subtitle languages are validated separately from ASR language selection.
            s.translate_from, s.translate_to = translation_pair
            s.gummy = (cfg["asr"].get("backend") == "aliyun_gummy")
            if s.gummy:
                cfg["asr"]["gummy"] = {"source": s.translate_from}
            s.subjects = [x.strip() for x in (m.get("subjects") or [])
                          if isinstance(x, str) and x.strip()]   # selected subject tags
            print(f"[start] ai_correct={s.ai_correct} smart_seg={s.smart_seg} "
                  f"backend={cfg['asr'].get('backend')} translate={s.translate_from}->{s.translate_to}", flush=True)
            # if a course is selected, use that course's term list and correction list
            course_id = m.get("course_id")
            if course_id:
                course = next((c for c in self.lib.courses() if c["id"] == course_id), None)
                # only recognize your own courses (someone else's course_id is ignored); owner stores a hash id
                if course and user_key != "owner" and course.get("owner") not in (None, s._owner_id()):
                    course = None
                if course:
                    s.course_id = course_id
                    s.course_name = course.get("name")
                    s.corrections = [r for r in (course.get("corrections") or [])
                                     if r.get("enabled", True) and r.get("from")]
                    hw = (course.get("hotwords") or "").strip()
                    if hw:
                        s.cfg["asr"]["_course_hotwords"] = hw
            if request is not None:
                self._recording_reference_terms(request, s)
            self.sessions[cid]["s"] = s                  # fill the slot we reserved above
            try:
                info = await asyncio.get_running_loop().run_in_executor(None, s.start)
            except Exception:
                self.sessions.pop(cid, None)             # start failed -> free the reserved slot
                raise
            self.sessions[cid].update({"detached_at": None, "starting": False})
            # hand out the sid at start: capturing blackboard shots during recording needs it to know where to store them
            emit({"type": "started", **info, "dir": s.rec.dir,
                  "sid": os.path.basename(s.rec.dir)})

        elif cmd == "stop":
            if sess:
                ent["stopping"] = True
                try:
                    path, meta = await asyncio.get_running_loop().run_in_executor(None, sess.stop)
                finally:
                    if self.sessions.get(cid) is ent:
                        self.sessions.pop(cid, None)
                if sess.course_id:
                    self.lib.assign(os.path.basename(path), sess.course_id)
                # after meta.json is persisted, sync into PG (title/duration_s/owner/course_id)
                try:
                    recordings_db.upsert_recording(
                        os.path.basename(path),
                        title=meta.get("title"),
                        owner=meta.get("owner"),
                        duration_s=meta.get("duration_s"),
                        course_id=sess.course_id or None,
                        meta=meta)
                except Exception:
                    traceback.print_exc()
                # the session is already removed from the table and _emit_to_cid can't find it -> send directly to this connection
                self._send_soon(ws, {"type": "stopped", "dir": path, "meta": meta,
                                     "sid": os.path.basename(path)})

        elif cmd == "pause":
            if sess:
                sess.paused = bool(m.get("value", True))
                if sess.paused:
                    sess._invalidate_preview()
                emit({"type": "notice",
                      "msg": "Paused" if sess.paused else "Resumed"})

        elif cmd == "rename":
            if sess:
                sidx = int(m["id"])
                name = m["name"]
                old = sess.rename(sidx, name)
                emit({"type": "renamed", "id": sidx, "old": old, "name": name})
                # backfill: apply this name to the same person (matched by voiceprint) across all past sessions too (runs in the background, doesn't block recording)
                try:
                    emb = sess.spk.centroid_of(sidx)
                    owner_id = self._to_owner_id(sess.user_key)
                    if emb is not None and (name or "").strip():
                        async def _bp():
                            n = await asyncio.get_running_loop().run_in_executor(
                                None, self._propagate_name, owner_id, name.strip(), emb)
                            if n:
                                emit({"type": "notice", "msg": f"Synced '{name}' to the same speaker across {n} past sessions"})
                        asyncio.ensure_future(_bp())
                except Exception:
                    traceback.print_exc()

        elif cmd == "mark":
            if sess:
                if sess.last_line_id is not None:
                    # mark "the line just spoken" (more intuitive), persist to marks.json and have the frontend turn it yellow
                    sid = os.path.basename(sess.rec.dir)
                    self._save_mark(sid, sess.last_line_id, "key")
                    emit({"type": "line_update", "id": sess.last_line_id, "kind": "key"})
                    emit({"type": "notice", "msg": "Marked previous sentence as key point"})
                else:
                    sess.pending_key = 1        # nothing emitted yet -> fall back to marking the next line
                    emit({"type": "notice", "msg": "Marking next sentence as key point"})

        elif cmd == "status":
            await ws.send_str(json.dumps(
                sess.status() if sess else {"type": "status", "running": False},
                ensure_ascii=False))

    # ---------- heartbeat ----------
    async def ticker(self):
        while True:
            await asyncio.sleep(1.0)
            now = time.time()
            for cid, ent in list(self.sessions.items()):
                s = ent.get("s")
                if s is None:
                    continue                       # a reserved-but-not-yet-started slot; nothing to tick yet
                if ent["ws"] is not None and s.running:
                    # Connected but silent for too long: the page is still there, the audio is not. Only for
                    # browser-mic sessions (a sound-card session never sends frames over the socket) and never
                    # while deliberately paused.
                    if (self.silent_stop > 0 and not getattr(s, "paused", False)
                            and isinstance(getattr(s, "cap", None), audio_mod.BrowserCapture)
                            and now - ent.get("last_audio", now) > self.silent_stop):
                        print(f"[silent_stop] cid={cid} No audio for {int(now - ent['last_audio'])}s; ending session", flush=True)
                        self._send_soon(ent["ws"], {"type": "notice",
                                                    "msg": "No microphone audio received for a prolonged period; session has been automatically saved and ended."})
                        self.sessions.pop(cid, None)
                        try:
                            await asyncio.get_running_loop().run_in_executor(None, s.stop)
                        except Exception:
                            traceback.print_exc()
                        continue
                    self._send_soon(ent["ws"], s.status())   # has a connection: push status
                elif ent["detached_at"] and now - ent["detached_at"] > self.detach_grace:
                    # disconnected past the grace period with no reconnect -> wrap up, persist, and free resources
                    self.sessions.pop(cid, None)
                    try:
                        await asyncio.get_running_loop().run_in_executor(None, s.stop)
                    except Exception:
                        traceback.print_exc()

    async def shutdown(self):
        """SIGTERM / restart. aiohttp waits for every open handler before it exits, and a page left open keeps
        its socket forever -- one idle page held shutdown ~29s (measured), so restarts ended in SIGKILL, and a
        class still recording was never stopped: its last half-sentence and meta.json were lost. So: wrap up
        running classes the same way the ticker does (stop() persists everything), then close every socket
        with 1012 'service restart' so pages reconnect on their own once the new process is up."""
        loop = asyncio.get_running_loop()
        running = [(cid, ent) for cid, ent in list(self.sessions.items())
                   if ent.get("s") is not None and ent["s"].running]
        if running:
            print(f"[shutdown] Finalizing {len(running)} active recording sessions", flush=True)
            for cid, ent in running:
                self.sessions.pop(cid, None)
                ws = ent.get("ws")
                if ws is not None and not ws.closed:
                    try:
                        await ws.send_str(json.dumps({"type": "notice", "msg": "Server is restarting; this session has been automatically saved and can be continued after restart."},
                                                     ensure_ascii=False))
                    except Exception:
                        pass
            try:
                await asyncio.wait_for(asyncio.gather(*(loop.run_in_executor(None, ent["s"].stop) for _, ent in running),
                                                      return_exceptions=True), timeout=45)
            except asyncio.TimeoutError:
                print("[shutdown] Shutdown timeout (45s); abandoning remaining sessions", flush=True)
        for ws in list(self._open_ws):
            try:
                await ws.close(code=WSCloseCode.SERVICE_RESTART, message=b"server restarting")
            except Exception:
                pass

    # ---------- tokens ----------
    def check_token(self, request):
        """The service listens on the LAN (or even the public internet), and any device that can reach it can send requests.
        Without this token, anyone could use your computer to record from the mic and browse all your class records."""
        if not self.token:
            return True
        got = (request.query.get("token")
               or request.headers.get("X-Token")
               or "")
        ok = secrets.compare_digest(got, self.token) if got else False
        # also accept logged-in users' session tokens -- registering/logging in is authentication, no need to copy the global token
        if not ok and got and self.accounts.session_user(got):
            ok = True
        # Only a WRONG token counts toward the brute-force lockout. No token at all is an anonymous
        # visitor -- someone on the login or registration page -- and counting those locked real users out
        # of signing up before they ever had a token to get wrong.
        if not ok and got:
            self._note_fail(request)
        return ok

    def is_admin(self, request):
        """Admin authorization: the global token (owner) or a logged-in user with role=admin. Voiceprint-library management is admin-only."""
        got = self._req_token(request)
        if not got:
            return False
        if self.token and secrets.compare_digest(got, self.token):
            return True
        u = self.accounts.session_user(got)
        return bool(u and u.get("role") == "admin")

    def _req_token(self, request):
        return request.query.get("token") or request.headers.get("X-Token") or ""

    def _user_key_for_token(self, token):
        """Token -> that account's voiceprint-library id. Global token (owner) = owner (reusing the old global library);
        logged-in user = their own email (one private library per account); otherwise None."""
        if not token:
            return None
        if self.token and secrets.compare_digest(token, self.token):
            return "owner"
        u = self.accounts.session_user(token)
        return (u.get("email") or u.get("name")) if u else None

    def _req_user_key(self, request):
        return self._user_key_for_token(self._req_token(request))

    # ---------- data isolation: an account can only view/edit its own sessions, courses, and timetable ----------
    def _owner_key(self, request):
        """Which account a request belongs to: logged-in user = email, global token (owner) = owner. Data ownership/isolation is based on this."""
        return self._req_user_key(request)

    @staticmethod
    def _to_owner_id(key):
        """Account id -> the stable ownership id used on disk (email hash, no plaintext leak). Global token = owner."""
        from voiceprint import _key_id
        return "owner" if key in (None, "", "owner") else _key_id(key)

    def _owner_id(self, request):
        return self._to_owner_id(self._owner_key(request))

    def _is_super(self, request):
        """Global-token owner: the machine's owner, who can access all data across accounts (ordinary logged-in users don't get this token)."""
        return self._owner_key(request) == "owner"

    def _token_ok(self, request):
        """Check whether a token is valid without side effects (used in middleware, so it doesn't trigger the brute-force counter)."""
        got = self._req_token(request)
        if not got:
            return False
        if self.token and secrets.compare_digest(got, self.token):
            return True
        return bool(self.accounts.session_user(got))

    def _session_owner(self, sid):
        """Read a session's owning account id: check meta.json first (persisted after stop), then owner.json
        (written at the start of recording). If neither exists (old data), return None."""
        d = self._session_dir(sid)
        try:
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
                o = json.load(f).get("owner")
                if o:
                    return o
        except Exception:
            pass
        try:
            with open(os.path.join(d, "owner.json"), encoding="utf-8") as f:
                return json.load(f).get("owner")
        except Exception:
            return None

    def _owns_session(self, request, sid):
        """Whether a session can be accessed: the global token sees everything; a logged-in user only sees their own sessions."""
        if self._is_super(request):
            return True
        if not sid or not os.path.isdir(self._session_dir(sid)):
            return False
        return self._session_owner(sid) == self._owner_id(request)

    # ---------- three things required once exposed to the public internet ----------
    def _client_ip(self, request):
        # with port forwarding, remote is the real source; only behind a reverse proxy do you need X-Forwarded-For
        fwd = request.headers.get("X-Forwarded-For", "")
        return (fwd.split(",")[0].strip() if fwd else None) or (request.remote or "?")

    def _note_fail(self, request):
        """Record a token error. Anyone brute-forcing tokens gets locked out."""
        ip = self._client_ip(request)
        now = time.time()
        rec = self._fails.get(ip, {"n": 0, "until": 0.0, "first": now})
        if now - rec["first"] > 600:            # reset the count after 10 minutes with no errors
            rec = {"n": 0, "until": 0.0, "first": now}
        rec["n"] += 1
        if rec["n"] >= 8:
            # 8 wrong tries in a row locks for 15 minutes, doubling with each further error, up to 6 hours
            lock = min(900 * (2 ** (rec["n"] - 8)), 6 * 3600)
            rec["until"] = now + lock
            print(f"[security] {ip} Incorrect token attempts: {rec['n']}; locked for {int(lock/60)} minutes")
        self._fails[ip] = rec

    def _locked(self, request):
        rec = self._fails.get(self._client_ip(request))
        return bool(rec and rec["until"] > time.time())

    def _access_log(self, request, status):
        """Keep an access log. Once exposed to the public internet, there must be a record of who hit your service and when."""
        try:
            line = (f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{self._client_ip(request)}\t"
                    f"{request.method}\t{request.path}\t{status}\n")
            with open(self.access_log_path, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass    # a failed log write must not affect the service

    # ---------- accounts ----------
    def _bearer(self, request):
        return (request.query.get("token") or request.headers.get("X-Token") or "")

    async def api_register_code(self, request):
        """Registration step one: send a 6-digit code to the given email. Already-registered emails are blocked outright."""
        import mailer
        try:
            m = await request.json()
            email = (m.get("email") or "").strip().lower()
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        if not email or "@" not in email or "." not in email.split("@")[-1]:
            return web.json_response({"error": "Invalid email format"}, status=400)
        try:
            if self.accounts.exists(email):
                return web.json_response({"error": "This email is already registered; please log in"}, status=409)
        except Exception:
            pass
        try:
            _cd = self.accounts.cooldown_error(email)
            if _cd:
                return web.json_response({"error": _cd}, status=403)
        except Exception:
            pass
        if not mailer.ready():
            return web.json_response({"error": "Email service is not configured on the server; cannot send verification code"}, status=503)
        now = time.time()
        # Evict expired codes so the dict can't grow without bound (each never-completed signup left one forever).
        self._reg_codes = {e: r for e, r in self._reg_codes.items() if now < r.get("exp", 0)}
        # Per-IP throttle so this token-less endpoint can't be used to mail-bomb arbitrary addresses
        # or burn the sender's reputation: at most 8 sends per hour from one IP.
        ip = self._client_ip(request)
        hits = [t for t in self._reg_ip.get(ip, []) if now - t < 3600]
        if len(hits) >= 8:
            return web.json_response({"error": "Requests too frequent; please try again later"}, status=429)
        rec = self._reg_codes.get(email)
        if rec and now - rec.get("sent", 0) < 60:
            return web.json_response({"error": "Verification code was just sent; please wait 1 minute before retrying"}, status=429)
        code = f"{secrets.randbelow(1000000):06d}"
        self._reg_codes[email] = {"code": code, "exp": now + 600, "tries": 0, "sent": now}
        try:
            await asyncio.get_running_loop().run_in_executor(None, mailer.send_code, email, code)
        except Exception as e:
            self._reg_codes.pop(email, None)   # send failed: drop the code so the user can retry immediately
            return web.json_response({"error": f"Failed to send verification code: {e}"}, status=502)
        hits.append(now)
        self._reg_ip[ip] = hits
        return web.json_response({"ok": True})

    async def api_register(self, request):
        """Registration step two: create the account after verifying the email code. The role is always forced to user, never letting a registrant self-declare as admin."""
        try:
            m = await request.json()
            email = (m.get("email") or "").strip().lower()
            code = (m.get("code") or "").strip()
            rec = self._reg_codes.get(email)
            now = time.time()
            if not rec or now > rec.get("exp", 0):
                return web.json_response({"error": "Verification code has expired; please request a new one"}, status=400)
            if rec.get("tries", 0) >= 5:
                return web.json_response({"error": "Too many incorrect verification attempts; please request a new one"}, status=429)
            if not code or code != rec.get("code"):
                rec["tries"] = rec.get("tries", 0) + 1
                return web.json_response({"error": "Incorrect verification code"}, status=400)
            # force role to user -- admins can only be set manually in the database by the owner.
            # run in a thread: pbkdf2 hashing (600k iters) + blocking psycopg would otherwise stall the loop.
            loop = asyncio.get_running_loop()
            token, user = await loop.run_in_executor(
                None, self.accounts.register, m.get("email"), m.get("name"), m.get("password"),
                "user", bool(m.get("is_minor")), m.get("age"))
            self._reg_codes.pop(email, None)   # burn after use
            if m.get("consents") and isinstance(m.get("consents"), dict):
                from privacy import consent as privacy_consent
                privacy_consent.record_bulk_consents(
                    email, m.get("consents"),
                    notice_version=m.get("notice_version"),
                    language=m.get("language", "en"),
                    ip_address=self._client_ip(request)
                )
            if m.get("is_minor") or (m.get("age") and int(m.get("age")) < 18):
                from privacy import children as privacy_children
                privacy_children.set_minor_status(
                    email, True,
                    guardian_name=m.get("guardian_name"),
                    guardian_contact=m.get("guardian_contact")
                )
            return web.json_response({"token": token, "user": user})
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        except Exception:
            return web.json_response({"error": "Registration failed"}, status=500)

    async def api_login(self, request):
        if self._locked(request):
            return web.json_response({"error": "Too many attempts. Please try again later."}, status=429)
        try:
            m = await request.json()
            # run in a thread: pbkdf2 verification is CPU-heavy (600k iters) and psycopg is blocking;
            # doing it inline would stall the event loop (and every live WS) when many log in at once.
            loop = asyncio.get_running_loop()
            token, user = await loop.run_in_executor(
                None, self.accounts.login, m.get("email"), m.get("password"))
            return web.json_response({"token": token, "user": user})
        except ValueError as e:
            self._note_fail(request)          # a wrong password also counts as a failure, to prevent brute-forcing
            return web.json_response({"error": str(e)}, status=401)
        except Exception:
            return web.json_response({"error": "Login failed"}, status=500)

    async def api_me(self, request):
        user = self.accounts.session_user(self._bearer(request))
        if not user:
            return web.json_response({"error": "Not authenticated"}, status=401)
        return web.json_response({"user": user})

    async def api_logout(self, request):
        self.accounts.logout(self._bearer(request))
        return web.json_response({"ok": True})

    async def api_account_delete(self, request):
        """Permanently delete the caller's OWN account and all of its data (irreversible).
        Re-requires the account password as a safety confirmation. Only deletes your own data."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if self._is_super(request):     # the machine's global-token owner is not a deletable account
            return web.json_response({"error": "Master account cannot be deleted"}, status=400)
        user = self.accounts.session_user(self._bearer(request))
        if not user or not user.get("email"):
            return web.json_response({"error": "Please log in first"}, status=401)
        email = user["email"]
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not self.accounts.verify(email, body.get("password") or ""):
            return web.json_response({"error": "Incorrect password"}, status=403)

        import shutil, glob
        owner_id = self._owner_id(request)          # email hash: on-disk ownership id
        root = self._records_root()
        removed = 0
        # 1) every session directory this account owns
        for name in os.listdir(root):
            d = os.path.join(root, name)
            if os.path.isdir(d) and self._session_owner(name) == owner_id:
                shutil.rmtree(d, ignore_errors=True)
                removed += 1
        # 2) this account's per-account json files (tags_/settings_/learned_terms_/...) + voiceprint library
        for p in glob.glob(os.path.join(root, f"*_{owner_id}.json")):
            try:
                os.remove(p)
            except OSError:
                pass
        try:
            os.remove(os.path.join(root, "voiceprints", f"lib_{owner_id}.json"))
        except OSError:
            pass
        # 3) recording index rows, then the account row + its login sessions
        try:
            recordings_db.delete_by_owner(owner_id)
        except Exception as e:
            print(f"[account-delete] recordings cleanup failed: {e}", flush=True)
        self.accounts.delete(email)
        print(f"[account-delete] {email} removed ({removed} sessions)", flush=True)
        return web.json_response({"ok": True})

    # ---------- DPDP Privacy & Engineering Controls ----------
    async def api_privacy_notices(self, request):
        lang = request.query.get("lang", "en")
        from privacy import consent as privacy_consent, rights as privacy_rights
        notice = privacy_consent.get_itemised_notice(lang, privacy_rights.get_grievance_officer_info(self.cfg))
        return web.json_response(notice)

    async def api_privacy_consent_get(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        from privacy import consent as privacy_consent
        consents = privacy_consent.get_user_consents(user_key)
        return web.json_response({"user_key": user_key, "consents": consents})

    async def api_privacy_consent_post(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON"}, status=400)
        from privacy import consent as privacy_consent
        version = body.get("notice_version")
        lang = body.get("language", "en")
        ip = self._client_ip(request)
        if "consents" in body and isinstance(body["consents"], dict):
            res = privacy_consent.record_bulk_consents(user_key, body["consents"], version, lang, ip)
            return web.json_response({"success": True, "consents": res})
        purpose = body.get("purpose")
        granted = bool(body.get("granted", True))
        if not purpose or purpose not in privacy_consent.VALID_PURPOSES:
            return web.json_response({"error": f"Invalid purpose. Valid: {list(privacy_consent.VALID_PURPOSES.keys())}"}, status=400)
        ok = privacy_consent.record_consent(user_key, purpose, granted, version, lang, ip)
        return web.json_response({"success": ok, "purpose": purpose, "granted": granted})

    async def api_privacy_consent_withdraw(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            body = {}
        purpose = body.get("purpose")
        all_consents = bool(body.get("all", False))
        from privacy import consent as privacy_consent
        if all_consents:
            privacy_consent.withdraw_all_consents(user_key)
        elif purpose:
            privacy_consent.withdraw_consent(user_key, purpose)
        else:
            return web.json_response({"error": "purpose or all=true is required"}, status=400)

        # Halt recording processing immediately within one request
        stopped = False
        if all_consents or purpose == "recording":
            for cid, ent in list(self.sessions.items()):
                if self.cid_user.get(cid) == user_key:
                    s = ent.get("s")
                    if s and getattr(s, "running", False):
                        try:
                            s.stop()
                            stopped = True
                        except Exception:
                            pass
                        ws = ent.get("ws")
                        if ws and not ws.closed:
                            asyncio.create_task(ws.send_str(json.dumps({
                                "type": "notice",
                                "msg": "Recording stopped immediately due to consent withdrawal."
                            })))
        return web.json_response({"success": True, "stopped_session": stopped})

    async def api_privacy_guardian_request(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            body = {}
        contact = (body.get("guardian_contact") or "").strip()
        name = (body.get("guardian_name") or "").strip()
        if not contact:
            return web.json_response({"error": "guardian_contact is required"}, status=400)
        from privacy import children as privacy_children
        res = privacy_children.request_guardian_otp(user_key, contact, name)
        return web.json_response(res)

    async def api_privacy_guardian_verify(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            body = {}
        otp = str(body.get("otp_code") or "").strip()
        if not otp:
            return web.json_response({"error": "otp_code is required"}, status=400)
        from privacy import children as privacy_children
        ok = privacy_children.verify_guardian_otp(user_key, otp)
        return web.json_response({"success": ok, "verified": ok})

    async def api_privacy_export(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        from privacy import rights as privacy_rights
        root = self._records_root()
        zip_bytes = privacy_rights.export_user_data(user_key, root, self.cfg)
        return web.Response(
            body=zip_bytes,
            content_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="dsar_export_{user_key}.zip"'}
        )

    async def api_privacy_erasure(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            body = {}
        pwd = body.get("password")
        if pwd and not self.accounts.verify(user_key, pwd):
            return web.json_response({"error": "Incorrect password"}, status=403)

        # Halt any running sessions
        for cid, ent in list(self.sessions.items()):
            if self.cid_user.get(cid) == user_key:
                s = ent.get("s")
                if s and getattr(s, "running", False):
                    try:
                        s.stop()
                    except Exception:
                        pass

        from privacy import rights as privacy_rights
        root = self._records_root()
        res = privacy_rights.cascade_erasure(user_key, root)
        return web.json_response(res)

    async def api_privacy_grievance_list(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        from privacy import rights as privacy_rights
        tickets = privacy_rights.list_grievance_tickets(user_key)
        return web.json_response({"tickets": tickets})

    async def api_privacy_grievance_create(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            body = {}
        subject = (body.get("subject") or "").strip()
        details = (body.get("details") or "").strip()
        if not subject or not details:
            return web.json_response({"error": "subject and details are required"}, status=400)
        from privacy import rights as privacy_rights
        res = privacy_rights.create_grievance_ticket(user_key, subject, details, self.cfg)
        return web.json_response(res)

    async def api_privacy_nomination_get(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        from privacy import rights as privacy_rights
        nom = privacy_rights.get_nomination(user_key)
        return web.json_response({"nomination": nom})

    async def api_privacy_nomination_post(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        try:
            body = await request.json()
        except Exception:
            body = {}
        name = (body.get("nominee_name") or "").strip()
        contact = (body.get("nominee_contact") or "").strip()
        rel = (body.get("relationship") or "").strip()
        if not name or not contact:
            return web.json_response({"error": "nominee_name and nominee_contact are required"}, status=400)
        from privacy import rights as privacy_rights
        ok = privacy_rights.set_nomination(user_key, name, contact, rel)
        return web.json_response({"success": ok})

    async def api_privacy_breach_register(self, request):
        if not self.check_token(request) or not self.is_admin(request):
            return web.json_response({"error": "Admin privilege required"}, status=403)
        from privacy import audit as privacy_audit
        incidents = privacy_audit.list_breach_incidents()
        return web.json_response({"incidents": incidents})

    async def api_privacy_breach_report(self, request):
        if not self.check_token(request) or not self.is_admin(request):
            return web.json_response({"error": "Admin privilege required"}, status=403)
        try:
            body = await request.json()
        except Exception:
            body = {}
        from privacy import audit as privacy_audit
        if "update" in body and body["update"]:
            ok = privacy_audit.update_breach_status(
                body.get("incident_id"),
                notified_board=body.get("notified_board"),
                notified_cert_in=body.get("notified_cert_in"),
                notified_users=body.get("notified_users"),
                status=body.get("status"),
                resolution_notes=body.get("resolution_notes")
            )
            return web.json_response({"success": ok})
        res = privacy_audit.record_breach_incident(
            incident_id=body.get("incident_id"),
            severity=body.get("severity", "medium"),
            description=body.get("description", ""),
            data_categories=body.get("data_categories"),
            affected_count=int(body.get("affected_count", 0))
        )
        return web.json_response(res)

    async def api_voiceprints_delete_all(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        import voiceprint
        root = self._records_root()
        count = voiceprint.delete_all_voiceprints(root, user_key)
        return web.json_response({"success": True, "deleted_count": count})

    async def api_privacy_retention_purge(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self.is_admin(request):
            return web.json_response({"error": "Admin privilege required"}, status=403)
        from privacy import retention as privacy_retention
        root = self._records_root()
        res = privacy_retention.run_retention_purge(root, self.cfg)
        return web.json_response(res)

    async def api_privacy_retention_warnings(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        user_key = self._user_key_for_token(self._req_token(request))
        from privacy import retention as privacy_retention
        warnings = privacy_retention.get_pending_retention_warnings(user_key)
        return web.json_response({"warnings": warnings})


    async def _run_academic_job(self, adapter, method, *args):
        loop = asyncio.get_running_loop()
        if adapter.provider != "ollama":
            return await loop.run_in_executor(None, method, *args)
        if any(entry.get("starting") or entry.get("stopping")
               or (entry.get("s") is not None and entry["s"].running)
               for entry in self.sessions.values()):
            raise web.HTTPServiceUnavailable(reason="Academic generation is deferred while captions are active. Try after stopping the recording.")
        if self._academic_job is not None and not self._academic_job.done():
            raise web.HTTPServiceUnavailable(reason="Another local academic generation is running. Try again shortly.")
        self._academic_job = loop.run_in_executor(None, method, *args)
        return await asyncio.shield(self._academic_job)

    async def api_summarize(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Request body is not valid JSON"}, status=400)

        # reading someone else's session from the server by sid/dir would be a privilege escalation -- isolate it. The case where the frontend supplies its own lines is unaffected.
        ref_sid = body.get("sid") or (os.path.basename(body["dir"]) if body.get("dir") else None)
        if ref_sid and not self._owns_session(request, ref_sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        try:
            language = summary_language(body.get("lang"))
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        _, saved_lines = self._load_lines(ref_sid) if ref_sid else (None, None)
        lines = saved_lines if saved_lines is not None else body.get("lines") or []
        if not lines:
            return web.json_response({"error": "No transcription content available to summarize"}, status=400)

        ds = DeepSeek(self.cfg)
        if not ds.ready:
            return web.json_response(
                {"error": ds.unavailable_reason or "The configured LLM is unavailable."},
                status=503)
        if ds.provider != "ollama" or not ds.is_local:
            return web.json_response({"error": "Lecture summaries require loopback Ollama"}, status=503)
        # recognize this session's blackboard shots and fold them into the summary
        board = ""
        sdir = self._session_dir(ref_sid) if ref_sid else None   # ownership-checked sid, not raw client `dir`
        if sdir and os.path.isdir(sdir):
            try:
                from board import board_content
                board = await asyncio.get_running_loop().run_in_executor(
                    None, lambda: board_content(sdir, self.cfg, local_only=True))
            except Exception:
                board = ""
        # Textbook grounding: if this course has a stored syllabus (by title or its subject tags), pass it in
        # as the authoritative textbook/chapter reference. If none is stored, summarize() still cross-references
        # the standard textbook from the title alone.
        syllabus = None
        try:
            from syllabus import load_syllabus
            root = self._records_root()
            cands = []
            if body.get("title"):
                cands.append(str(body["title"]).strip())
            if sdir and os.path.isdir(sdir):
                try:
                    with open(os.path.join(sdir, "meta.json"), encoding="utf-8") as f:
                        mj = json.load(f)
                    for tg in (mj.get("tags") or []):
                        if isinstance(tg, str) and tg.strip():
                            cands.append(tg.strip())
                except Exception:
                    pass
            import re as _re
            for c in list(cands):   # also try a cleaned base name (strip Lecture X / (1) suffixes)
                base = _re.sub(r"\s*(?:\u7b2c?\s*\d+\s*[\u8bb2\u8bfe\u8282]?|(?:Lecture|Lesson|Session)\s*\d+)\s*$", "", c)
                base = _re.sub(r"\s*[（(]\s*\d+\s*[）)]\s*$", "", base).strip()
                if base and base != c:
                    cands.append(base)
            seen = set()
            for name in cands:
                if not name or name in seen:
                    continue
                seen.add(name)
                syllabus = load_syllabus(root, name)
                if syllabus:
                    break
        except Exception:
            syllabus = None
        # Course material from the class file library:
        #   manual mode -> the user ticked file_ids; auto mode -> score the hidden index against the transcript.
        materials, used_files = [], []
        try:
            import class_files as _cf
            d = self._class_files_dir(request)
            lib = self._read_account_json(request, "class_files", []) or []
            picks = []
            fids = [str(x) for x in (body.get("file_ids") or []) if x]
            if fids:
                picks = [f for f in fids if any(x.get("id") == f for x in lib)]
            elif body.get("auto"):
                idx = self._read_account_json(request, "class_files_index", {}) or {}
                text = "\n".join(str(l.get("text", "")) for l in lines)
                picks = _cf.pick_relevant(text, idx, lib)
            if picks:
                materials = await asyncio.to_thread(_cf.load_materials, d, picks, lib)
                used_files = [m["name"] for m in materials]
        except Exception:
            materials, used_files = [], []
        try:
            out = await self._run_academic_job(
                ds, ds.summarize, lines, body.get("title"), board,
                language, syllabus, materials)
        except web.HTTPServiceUnavailable as exc:
            return web.json_response({"error": exc.reason}, status=503)
        except Exception as e:
            return web.json_response({"error": f"DeepSeek call failed: {e}"}, status=502)
        if used_files:
            out["used_files"] = used_files  # Supplemental references selected for this lecture
        return web.json_response(out)

    async def api_sessions(self, request):
        """List the class records stored on this machine, for the web history page."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        root = os.path.normpath(os.path.join(HERE, self.cfg["server"]["records_dir"]))
        me = self._owner_id(request)
        su = self._is_super(request)         # the global-token owner sees everything
        # the list now reads from the recordings table (index) instead of scanning meta.json per directory; data isolation filters by the table's owner.
        # reconstruct the old response from the stored full meta: entry = {"id": name, "dir": d, **meta}, then layer the summary on top.
        out = []
        for r in recordings_db.list_recordings(owner=me, superuser=su):
            sid = r["sid"]
            m = r.get("meta") or {}
            if isinstance(m, str):
                try:
                    m = json.loads(m)
                except Exception:
                    m = {}
            kp = r.get("key_points") or []
            if isinstance(kp, str):
                try:
                    kp = json.loads(kp)
                except Exception:
                    kp = []
            entry = {"id": sid, "dir": os.path.join(root, sid), **m}
            if r.get("has_summary") or r.get("summary"):
                entry["summary"] = r.get("summary", "")
                entry["key_points"] = kp
                entry["has_summary"] = bool(r.get("summary"))
            out.append(entry)
        return web.json_response({"sessions": out})

    # ---------- records: read / edit / edit history ----------
    def _records_root(self):
        return os.path.normpath(os.path.join(HERE, self.cfg["server"]["records_dir"]))

    def _session_dir(self, sid):
        return os.path.join(self._records_root(), os.path.basename(sid))

    def _oss_url(self, local_path, disposition=None, inline=False, content_type=None):
        """If a local file has a matching object on OSS, return its signed direct link (for a 302 redirect), else None.
        inline=True + content_type is for PDF preview: force inline display so the browser doesn't download it as an attachment."""
        try:
            import oss_store
            if not oss_store.enabled():
                return None
            rel = os.path.relpath(local_path, self._records_root()).replace(os.sep, "/")
            if rel.startswith(".."):
                return None
            return oss_store.signed_url(rel, disposition=disposition, inline=inline, content_type=content_type)
        except Exception:
            return None

    def _read_bytes(self, local_path):
        """Read a file under records: read local if present; if not (content offloaded to OSS and deleted locally), fetch from OSS."""
        try:
            if os.path.exists(local_path):
                with open(local_path, "rb") as f:
                    return f.read()
        except Exception:
            return None
        try:
            import oss_store
            rel = os.path.relpath(local_path, self._records_root()).replace(os.sep, "/")
            if rel.startswith(".."):
                return None
            return oss_store.read_bytes(rel)
        except Exception:
            return None

    def _load_lines(self, sid):
        """Read the transcript and layer all past edits over it (the original file stays untouched, edits stored separately)."""
        d = self._session_dir(sid)
        p = os.path.join(d, "transcript.jsonl")
        raw = self._read_bytes(p)
        if raw is None:
            return None, None
        lines = [json.loads(x) for x in raw.decode("utf-8").splitlines() if x.strip()]
        edits = self._load_edits(sid)
        latest = {}
        for e in edits:
            latest[e["line_id"]] = e
        for l in lines:
            e = latest.get(l.get("id"))
            if e:
                l["text"] = e["after"]
                l["highlight_spans"] = rematch_spans(l["text"], l.get("highlight_spans"))
                l["edited"] = True
        # manual marks (key/define/clear) override kind -- stored in marks.json, the original transcript untouched
        marks = self._load_marks(sid)
        for l in lines:
            key = str(l.get("id"))
            if key in marks:
                l["kind"] = marks[key]      # may be "key"/"define"/None
        # speaker rename (override the name by speaker_id) -- stored in speaker_names.json, the original transcript untouched.
        # renames during and after recording both write here, so every line from this speaker is changed consistently.
        names = self._load_speaker_names(sid)
        if names:
            for l in lines:
                nm = names.get(str(l.get("speaker_id")))
                if nm:
                    l["speaker"] = nm
        # Attach independently persisted subtitles and their lifecycle state.
        try:
            translation_path = os.path.join(d, "translations.json")
            trans = {}
            if os.path.exists(translation_path):
                with open(translation_path, encoding="utf-8") as f:
                    trans = json.load(f)
            status_path = os.path.join(d, "translation_status.json")
            states = {}
            if os.path.exists(status_path):
                with open(status_path, encoding="utf-8") as f:
                    states = json.load(f)
            for line in lines:
                key = str(line.get("id"))
                translated = trans.get(key)
                if isinstance(translated, str) and translated:
                    line["translation"] = translated
                    line["translation_status"] = "ready"
                    continue
                state = states.get(key)
                if isinstance(state, dict) and isinstance(state.get("status"), str):
                    line["translation_status"] = state["status"]
                    if state.get("error"):
                        line["translation_error"] = state["error"]
        except (OSError, ValueError, TypeError) as exc:
            print(f"[translate] failed to load saved subtitles for {sid}: {exc}", flush=True)
        return d, lines

    # ---------- manual key/define marks (marks.json, works live and in history) ----------
    def _marks_path(self, sid):
        return os.path.join(self._session_dir(sid), "marks.json")

    def _load_marks(self, sid):
        p = self._marks_path(sid)
        if not os.path.exists(p):
            return {}
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_mark(self, sid, line_id, kind):
        """kind in {'key','define',None}. None means clearing the mark (force no highlight)."""
        p = self._marks_path(sid)
        marks = self._load_marks(sid)
        marks[str(line_id)] = kind
        with open(p, "w", encoding="utf-8") as f:
            json.dump(marks, f, ensure_ascii=False, indent=2)

    # ---------- speaker rename (speaker_names.json, editable during and after recording) ----------
    def _speaker_names_path(self, sid):
        return os.path.join(self._session_dir(sid), "speaker_names.json")

    def _load_speaker_names(self, sid):
        p = self._speaker_names_path(sid)
        if not os.path.exists(p):
            return {}
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _save_speaker_name(self, sid, speaker_id, name):
        p = self._speaker_names_path(sid)
        names = self._load_speaker_names(sid)
        name = (name or "").strip()
        if name:
            names[str(speaker_id)] = name
        else:
            names.pop(str(speaker_id), None)   # empty value = clear the custom name and restore the default
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(names, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)

    def _propagate_name(self, owner_id, name, embedding, exclude_sid=None):
        """Rename backfill: apply name to speakers matching this person's voiceprint across **all past sessions** of the account,
        so that "renaming once also renames the same person in the past". Compares on the fly using each session's cached speakers.json, and returns how many sessions were changed."""
        import numpy as np
        import voiceprint
        if not name:
            return 0
        e = np.asarray(embedding, dtype=np.float32)
        n = float(np.linalg.norm(e))
        if e.size == 0 or n == 0:
            return 0
        e = e / n
        root = self._records_root()
        th = self.cfg["speaker"].get("voiceprint_threshold", VOICEPRINT_THRESHOLD)
        spk = self._voice_embedder()
        # snapshot to a list first: this runs in a worker thread while the event loop mutates self.sessions,
        # so iterating .values() directly can raise "dictionary changed size during iteration".
        skip = {os.path.basename(ent["s"].rec.dir) for ent in list(self.sessions.values())
                if ent.get("s") is not None}       # skip the session currently recording (handled by live rename)
        if exclude_sid:
            skip.add(os.path.basename(exclude_sid))   # the session being renamed here isn't counted in the "backfill" total
        changed = 0
        for sname in os.listdir(root):
            d = os.path.join(root, sname)
            if not os.path.isdir(d) or sname in skip:
                continue
            if self._session_owner(sname) != owner_id:    # only backfill your own sessions
                continue
            data = voiceprint.extract_session_voices(d, spk.embed)
            if not data:
                continue
            hit = False
            for sp in data.get("speakers", []):
                emb = sp.get("embedding") or []
                ee = np.asarray(emb, dtype=np.float32)
                nn = float(np.linalg.norm(ee))
                if ee.size and nn and float(np.dot(e, ee / nn)) >= th:
                    self._save_speaker_name(sname, sp.get("idx"), name)
                    hit = True
            if hit:
                changed += 1
        return changed

    async def api_rename_speaker(self, request):
        """Rename a speaker in a session (used after recording; during recording use the WS rename). Overrides by speaker_id,
        so every line from this person is changed consistently; records the voiceprint+name into this account's voiceprint library; and **backfills the same person across all past sessions**."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not os.path.isdir(self._session_dir(sid)):
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            body = await request.json()
            speaker_id = int(body["speaker_id"])
            name = str(body.get("name") or "").strip()
        except Exception:
            return web.json_response({"error": "Invalid parameters, requires speaker_id and name"}, status=400)
        self._save_speaker_name(sid, speaker_id, name)
        # learn the voiceprint + backfill history (both run in the thread pool, so the request isn't blocked)
        learned, propagated = False, 0
        if name:
            def work():
                import voiceprint
                spk = self._voice_embedder()
                data = voiceprint.extract_session_voices(self._session_dir(sid), spk.embed)
                sp = next((x for x in (data or {}).get("speakers", [])
                           if x.get("idx") == speaker_id), None)
                if not (sp and sp.get("embedding")):
                    return False, 0
                voiceprint.upsert_voice(self._records_root(), name, sp["embedding"],
                                        key=self._owner_key(request))
                # backfill scope = this session's owning account (usually the requester; when the global token acts on their behalf, it still backfills under that account)
                n = self._propagate_name(self._session_owner(sid), name, sp["embedding"],
                                         exclude_sid=sid)
                return True, n
            try:
                learned, propagated = await asyncio.get_running_loop().run_in_executor(None, work)
            except Exception:
                traceback.print_exc()
        return web.json_response({"ok": True, "speaker_id": speaker_id, "name": name,
                                  "learned_voiceprint": learned, "propagated_sessions": propagated})

    # ---------- class notes (one note.txt per session) ----------
    async def api_get_note(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self._owns_session(request, request.match_info["sid"]):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        p = os.path.join(self._session_dir(request.match_info["sid"]), "note.txt")
        raw = self._read_bytes(p)
        text = raw.decode("utf-8") if raw else ""
        return web.json_response({"note": text})

    async def api_save_note(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        if not os.path.isdir(self._session_dir(sid)):
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            m = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        with open(os.path.join(self._session_dir(sid), "note.txt"), "w", encoding="utf-8") as f:
            f.write(str(m.get("note") or ""))
        return web.json_response({"ok": True})

    async def api_mark_line(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        if not os.path.isdir(self._session_dir(sid)):
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            body = await request.json()
            line_id = int(body["line_id"])
            kind = body.get("kind")
            if kind not in ("key", "define", None):
                raise ValueError
        except Exception:
            return web.json_response({"error": "Invalid parameters, requires line_id and kind (key/define/null)"}, status=400)
        self._save_mark(sid, line_id, kind)
        return web.json_response({"ok": True, "line_id": line_id, "kind": kind})

    async def api_autohighlight(self, request):
        """Post-class one-click supplementary highlighting: DeepSeek reads the whole transcript and marks the
        definitions/key points the zero-latency real-time rules can't catch (multi-sentence, keyword-free ones).
        Writes to marks.json, so it merges with manual marks and shows both live and in history."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        if not os.path.isdir(self._session_dir(sid)):
            return web.json_response({"error": "Record not found"}, status=404)
        ds = DeepSeek(self.cfg)
        if not ds.ready:
            return web.json_response({"error": "DeepSeek key is not configured; cannot auto-highlight"}, status=400)
        d, lines = self._load_lines(sid)
        if not lines:
            return web.json_response({"error": "Record not found"}, status=404)
        texts = [l.get("text", "") for l in lines]
        topic = ""
        try:
            with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
                topic = (json.load(f).get("title") or "").strip()
        except Exception:
            pass
        try:
            res = await asyncio.get_running_loop().run_in_executor(
                None, ds.highlight_lines, texts, topic)
        except Exception as e:
            return web.json_response({"error": f"Highlight failed: {e}"}, status=500)
        marks = self._load_marks(sid)
        # Idempotent re-run: revert the marks WE set last time (only those the user hasn't since changed),
        # so clicking Auto-Highlight again replaces the old auto set instead of piling on. Manual marks are untouched.
        auto_path = os.path.join(self._session_dir(sid), "autohl.json")
        prev_auto = {}
        try:
            if os.path.exists(auto_path):
                with open(auto_path, encoding="utf-8") as f:
                    prev_auto = json.load(f) or {}
        except Exception:
            prev_auto = {}
        for k, kind in prev_auto.items():
            if marks.get(k) == kind:      # unchanged by the user since -> drop it
                marks.pop(k, None)
        new_auto = {}
        added = 0
        for idx in res.get("define", []):
            if 0 <= idx < len(lines):
                k = str(lines[idx].get("id"))
                if k in marks and k not in prev_auto:   # a manual mark/clear -> leave it alone
                    continue
                marks[k] = "define"
                new_auto[k] = "define"
                added += 1
        for idx in res.get("key", []):
            if 0 <= idx < len(lines):
                k = str(lines[idx].get("id"))
                if k in new_auto:                        # already a define this run
                    continue
                if k in marks and k not in prev_auto:    # a manual mark/clear -> leave it alone
                    continue
                marks[k] = "key"
                new_auto[k] = "key"
                added += 1
        with open(self._marks_path(sid), "w", encoding="utf-8") as f:
            json.dump(marks, f, ensure_ascii=False, indent=2)
        with open(auto_path, "w", encoding="utf-8") as f:
            json.dump(new_auto, f, ensure_ascii=False, indent=2)
        return web.json_response({"ok": True, "added": added,
                                  "define": len(res.get("define", [])),
                                  "key": len(res.get("key", []))})

    def _load_edits(self, sid):
        p = os.path.join(self._session_dir(sid), "edits.jsonl")
        if not os.path.exists(p):
            return []
        with open(p, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    async def api_transcript(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        d, lines = self._load_lines(sid)
        if lines is None:
            return web.json_response({"error": "Record not found"}, status=404)
        return web.json_response({"dir": d, "lines": lines})

    async def api_edit_line(self, request):
        """Edit one transcript line. The original file is never touched; edits are only appended to edits.jsonl --
        so the "edit history" is real and traceable, not a fake panel."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        d, lines = self._load_lines(sid)
        if lines is None:
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            body = await request.json()
            line_id = int(body["line_id"])
            after = str(body["text"])
        except Exception:
            return web.json_response({"error": "Invalid parameters, requires line_id and text"}, status=400)

        cur = next((l for l in lines if l.get("id") == line_id), None)
        if cur is None:
            return web.json_response({"error": "Line not found"}, status=404)
        if cur["text"] == after:
            return web.json_response({"ok": True, "unchanged": True})

        rec = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "line_id": line_id,
               "before": cur["text"], "after": after,
               "by": body.get("by") or "User", "ts": cur.get("ts", "")}
        with open(os.path.join(d, "edits.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
        return web.json_response({"ok": True, "edit": rec})

    async def api_edits(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self._owns_session(request, request.match_info["sid"]):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        return web.json_response({"edits": list(reversed(self._load_edits(request.match_info["sid"])))})

    # ---------- AI summary: save / read (persisted to summary.json, visible on refresh and in the list) ----------
    def _summary_path(self, sid):
        return os.path.join(self._session_dir(sid), "summary.json")

    def _load_summary(self, sid):
        p = self._summary_path(sid)
        raw = self._read_bytes(p)
        if raw is None:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    async def api_save_summary(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        d = self._session_dir(sid)
        if not os.path.isdir(d):
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            m = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        if not isinstance(m, dict):
            return web.json_response({"error": "Invalid parameters"}, status=400)
        previous = self._load_summary(sid) or {}
        if not isinstance(previous, dict):
            previous = {}
        try:
            language = summary_language(m.get("summary_language", previous.get("summary_language")))
        except ValueError as exc:
            return web.json_response({"error": str(exc)}, status=400)
        sections = m.get("evidence_sections", previous.get("evidence_sections"))
        citations = m.get("summary_citations", previous.get("summary_citations"))
        data = {
            "summary": str(m.get("summary") or ""),
            "key_points": list(m.get("key_points") or []),
            "evidence_sections": sections[:48] if isinstance(sections, list) else [],
            "summary_citations": citations[:56] if isinstance(citations, list) else [],
            "summary_language": language,
            "corrections": list(m.get("corrections") or []),
            "applied": list(m.get("applied") or []),
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            _atomic_json_write(self._summary_path(sid), data)
        except OSError:
            return web.json_response({"error": "Summary could not be saved"}, status=500)
        # sync the summary into PG (summary/key_points/has_summary); files remain the source of truth
        try:
            recordings_db.upsert_recording(
                os.path.basename(sid),
                summary=data["summary"],
                key_points=data["key_points"],
                has_summary=bool(data["summary"]))
        except Exception:
            traceback.print_exc()
        return web.json_response({"ok": True, **data})

    async def api_get_summary(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self._owns_session(request, request.match_info["sid"]):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        return web.json_response(self._load_summary(request.match_info["sid"]) or {})

    async def api_learn_term(self, request):
        """Personalization feedback: after the user one-click-fixes a homophone error, learn the "correct term",
        so later sessions' term_fix auto-corrects this error. Returns whether something new was learned + the current learned-term count."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            m = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        key = self._req_user_key(request)   # learn per-account, not globally
        added = add_learned_term(self.cfg, m.get("term"), key,
                                 wrong=m.get("wrong"), sid=m.get("sid"))
        return web.json_response({"ok": True, "added": added,
                                  "count": len(load_learned_terms(self.cfg, key))})

    async def api_import_timetable(self, request):
        """Timetable screenshot -> local OCR -> DeepSeek structures it into a course list. The image never leaves the server."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        ds = DeepSeek(self.cfg)
        if not ds.ready:
            return web.json_response({"error": "DeepSeek key is not configured; cannot recognize timetable"}, status=400)
        try:
            import base64
            m = await request.json()
            img = m.get("image") or ""
            if "," in img and img.strip().startswith("data:"):
                img = img.split(",", 1)[1]
            raw = base64.b64decode(img)
        except Exception:
            return web.json_response({"error": "Invalid image parameters"}, status=400)
        try:
            from timetable import extract_timetable
            result = await asyncio.get_running_loop().run_in_executor(
                None, extract_timetable, raw, ds, self.cfg)
        except Exception as e:
            return web.json_response({"error": f"Recognition failed: {e}"}, status=500)
        return web.json_response(result)

    async def api_import_timetable_pdf(self, request):
        """PDF timetable -> render page 1 to a PNG (poppler's pdftoppm) -> the same OCR/vision extraction as a
        screenshot. Robust for text-based and image-only/scanned PDFs alike; the file never leaves the server."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        ds = DeepSeek(self.cfg)
        if not ds.ready:
            return web.json_response({"error": "DeepSeek key is not configured; cannot recognize timetable"}, status=400)
        try:
            import base64
            m = await request.json()
            b = m.get("pdf") or ""
            if "," in b and b.strip().startswith("data:"):
                b = b.split(",", 1)[1]
            raw = base64.b64decode(b)
        except Exception:
            return web.json_response({"error": "Invalid PDF parameters"}, status=400)
        if not raw:
            return web.json_response({"error": "PDF is empty"}, status=400)

        def _render_and_extract(pdf_bytes):
            import tempfile
            import subprocess
            from timetable import extract_timetable
            with tempfile.TemporaryDirectory() as td:
                pdfp = os.path.join(td, "in.pdf")
                with open(pdfp, "wb") as f:
                    f.write(pdf_bytes)
                prefix = os.path.join(td, "page")
                # single first page, 200 DPI -> <prefix>.png
                subprocess.run(["pdftoppm", "-png", "-singlefile", "-r", "200", "-f", "1", "-l", "1", pdfp, prefix],
                               check=True, capture_output=True, timeout=90)
                with open(prefix + ".png", "rb") as f:
                    png = f.read()
            return extract_timetable(png, ds, self.cfg)

        try:
            result = await asyncio.get_running_loop().run_in_executor(None, _render_and_extract, raw)
        except FileNotFoundError:
            return web.json_response({"error": "Server is missing pdftoppm (poppler); cannot render PDF"}, status=500)
        except Exception as e:
            return web.json_response({"error": f"PDF rendering or recognition failed: {e}"}, status=500)
        return web.json_response(result)

    # ---------- ASR provider dynamic capabilities & languages ----------
    async def api_asr_providers(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        import asr
        return web.json_response({"providers": asr.list_providers()})

    async def api_asr_languages(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        import asr
        pname = request.query.get("provider") or self.cfg.get("asr", {}).get("backend")
        return web.json_response({"languages": asr.get_languages(pname)})

    async def api_asr_active(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        backend = self.cfg.get("asr", {}).get("backend", "whisper")
        lang = self.cfg.get("asr", {}).get("language", "en-IN")
        return web.json_response({"active_provider": backend, "language": lang})

    # ---------- Timetable & Bell Schedule ----------
    async def api_get_bell_schedule(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        from timetable import get_bell_schedule
        return web.json_response({"schedule": get_bell_schedule(self._records_root())})

    async def api_save_bell_schedule(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
            schedule = list(body.get("schedule") or [])
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        from timetable import save_bell_schedule
        save_bell_schedule(self._records_root(), schedule)
        return web.json_response({"ok": True, "count": len(schedule)})

    async def api_timetable_import_csv(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
            csv_content = str(body.get("csv") or "")
        except Exception:
            return web.json_response({"error": "Invalid CSV payload"}, status=400)
        from timetable import parse_csv_timetable
        result = parse_csv_timetable(csv_content)
        return web.json_response(result)

    async def api_timetable_import_ics(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
            ics_content = str(body.get("ics") or "")
        except Exception:
            return web.json_response({"error": "Invalid ICS payload"}, status=400)
        from timetable import parse_ics_timetable
        result = parse_ics_timetable(ics_content)
        return web.json_response(result)

    async def api_syllabus_upload(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            import base64
            body = await request.json()
            b64_file = body.get("file") or ""
            if "," in b64_file and b64_file.strip().startswith("data:"):
                b64_file = b64_file.split(",", 1)[1]
            raw = base64.b64decode(b64_file)
            filename = str(body.get("filename") or "syllabus.pdf")
        except Exception:
            return web.json_response({"error": "Invalid document payload"}, status=400)
        from timetable import parse_syllabus_document
        ds = DeepSeek(self.cfg)
        result = await asyncio.get_running_loop().run_in_executor(
            None, parse_syllabus_document, raw, filename, ds, self.cfg
        )
        return web.json_response(result)

    # ---------- Translation on-demand ----------
    async def api_translate(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
            text = body.get("text", "")
            src = body.get("source_lang", "en")
            tgt = body.get("target_lang", "hi")
            if not isinstance(text, str):
                raise ValueError("text must be a string")
            validate_translation_pair(src, tgt)
        except TranslationLanguageError as exc:
            return web.json_response({"error": str(exc), "code": "unsupported_language"}, status=400)
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        from translation import TranslationAdapter
        from translation.adapter import AlreadyInTargetLanguage
        adapter = TranslationAdapter(self.cfg)
        try:
            translated = await asyncio.get_running_loop().run_in_executor(
                None, adapter.translate_text, text, src, tgt
            )
        except AlreadyInTargetLanguage:
            return web.json_response({
                "status": "already_target", "source_lang": src, "target_lang": tgt,
            })
        except PermissionError as exc:
            return web.json_response({"error": str(exc), "code": "translation_unavailable"}, status=503)
        except (OSError, ValueError):
            return web.json_response({"error": "Translation failed. The source text is unchanged.",
                                      "code": "translation_failed"}, status=502)
        return web.json_response({
            "status": "translated", "translated_text": translated,
            "source_lang": src, "target_lang": tgt,
        })

    async def api_retry_translation(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        _, lines = self._load_lines(sid)
        if lines is None:
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            line_id = int(request.match_info["line_id"])
            line = next((item for item in lines if item.get("id") == line_id), None)
            if line is None:
                return web.json_response({"error": "Caption not found"}, status=404)
            directory = self._session_dir(sid)
            with open(os.path.join(directory, "meta.json"), encoding="utf-8") as handle:
                meta = json.load(handle)
            source, target = validate_translation_pair(
                meta.get("translate_from"), meta.get("translate_to")
            )
        except (OSError, ValueError, TypeError, TranslationLanguageError) as exc:
            return web.json_response({"error": str(exc)}, status=400)
        if line.get("translation"):
            return web.json_response({
                "status": "translated", "translated_text": line["translation"],
                "source_lang": source, "target_lang": target,
            })

        retry_key = (os.path.normcase(os.path.abspath(directory)), line_id)
        if retry_key in self._translation_retry_inflight:
            return web.json_response({"error": "Translation retry is already in progress."}, status=409)
        if self._translation_retry_slots.locked():
            return web.json_response({"error": "Translation retry capacity is busy; try again shortly."},
                                     status=429)
        await self._translation_retry_slots.acquire()
        self._translation_retry_inflight.add(retry_key)
        try:
            from translation import TranslationAdapter
            from translation.adapter import AlreadyInTargetLanguage
            try:
                adapter = TranslationAdapter(self.cfg)
                translated = await asyncio.get_running_loop().run_in_executor(
                    None, adapter.translate_text, line.get("text", ""), source, target
                )
                _persist_translation_to_dir(directory, line_id, translated)
            except AlreadyInTargetLanguage as exc:
                try:
                    _persist_translation_status_to_dir(
                        directory, line_id, "not_needed", str(exc)
                    )
                except (OSError, ValueError, TypeError) as persist_exc:
                    return web.json_response({
                        "error": f"Translation status could not be saved: {persist_exc}",
                        "code": "translation_persistence_failed",
                    }, status=502)
                return web.json_response({
                    "status": "already_target", "source_lang": source, "target_lang": target,
                })
            except PermissionError as exc:
                try:
                    _persist_translation_status_to_dir(directory, line_id, "unavailable", str(exc))
                except (OSError, ValueError, TypeError) as persist_exc:
                    return web.json_response({
                        "error": f"{exc}; translation status could not be saved: {persist_exc}",
                        "code": "translation_persistence_failed",
                    }, status=502)
                return web.json_response({"error": str(exc), "code": "translation_unavailable"}, status=503)
            except (OSError, ValueError, TypeError) as exc:
                try:
                    _persist_translation_status_to_dir(directory, line_id, "failed", str(exc))
                except (OSError, ValueError, TypeError) as persist_exc:
                    return web.json_response({
                        "error": f"{exc}; translation status could not be saved: {persist_exc}",
                        "code": "translation_persistence_failed",
                    }, status=502)
                return web.json_response({
                    "error": f"Translation retry failed: {exc}", "code": "translation_failed",
                }, status=502)
            return web.json_response({
                "status": "translated", "translated_text": translated,
                "source_lang": source, "target_lang": target,
            })
        finally:
            self._translation_retry_inflight.discard(retry_key)
            self._translation_retry_slots.release()

    # ---------- reference material: course syllabus ----------
    async def api_syllabus_list(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        from syllabus import syllabus_dir
        d = syllabus_dir(self._records_root())
        items = []
        for f in sorted(fn for fn in os.listdir(d) if fn.endswith(".json")):
            src = "standard"
            try:
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    src = json.load(fh).get("source", "standard")
            except Exception:
                pass
            items.append({"name": f[:-5], "official": src == "official"})
        return web.json_response({"courses": items})

    async def api_syllabus_get(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        from syllabus import load_syllabus
        data = load_syllabus(self._records_root(), request.match_info["name"])
        if not data:
            return web.json_response({"error": "Syllabus not found for this course"}, status=404)
        return web.json_response(data)

    async def api_syllabus_schools(self, request):
        """Return the official syllabus catalog for a school (course names/titles only; PDFs go through the proxy endpoint)."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        from syllabus_official import load_catalog
        cat = load_catalog(self._records_root())
        schools = []
        for sc in cat.get("schools", []):
            items = []
            for it in sc.get("items", []):
                if not it.get("course"):
                    continue
                if it.get("pdf_url"):
                    kind = "pdf"
                elif it.get("page_url"):
                    kind = "page"
                else:
                    continue
                items.append({"course": it.get("course"), "title": it.get("title") or it.get("course"),
                              "source_page": it.get("source_page", ""), "note": it.get("note", ""),
                              "kind": kind})
            if items:
                schools.append({"id": sc.get("id"), "name": sc.get("name"), "items": items})
        return web.json_response({"schools": schools})

    async def api_syllabus_official_pdf(self, request):
        """Fetch and cache a school-course's official PDF, then return it inline."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        from syllabus_official import cache_pdf
        school = request.match_info["school"]
        course = request.match_info["course"]
        local = await asyncio.get_running_loop().run_in_executor(
            None, cache_pdf, self._records_root(), school, course)
        if not local or not os.path.exists(local):
            return web.json_response({"error": "Could not obtain official PDF for this course"}, status=404)
        # syllabus PDFs are served inline straight from local (small, reference material, never offloaded to OSS).
        # not via OSS: the bucket forces Content-Disposition: attachment on private objects and ignores inline overrides,
        # which turns the browser preview into a download. A local FileResponse fully controls the inline header.
        return web.FileResponse(local, headers={"Content-Type": "application/pdf",
                                                 "Content-Disposition": "inline"})

    async def api_syllabus_official_page(self, request):
        """Web official syllabus: fetch the remote HTML, inject <base>, and return it inline (for iframe preview)."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        from syllabus_official import cache_page
        school = request.match_info["school"]
        course = request.match_info["course"]
        local = await asyncio.get_running_loop().run_in_executor(
            None, cache_page, self._records_root(), school, course)
        if not local or not os.path.exists(local):
            return web.json_response({"error": "Could not obtain web syllabus for this course"}, status=404)
        with open(local, "rb") as f:
            data = f.read()
        # no charset, so the page's own <meta charset> decides the encoding (some are GBK)
        return web.Response(body=data, content_type="text/html")

    # ---------- voiceprints: past voices / voiceprint library ----------
    def _voice_embedder(self):
        """A SpeakerID for voiceprint extraction (lazily loaded and reused, not part of live sessions)."""
        if getattr(self, "_vp_spk", None) is None:
            from speaker import SpeakerID
            self._vp_spk = SpeakerID(self.cfg)
        return self._vp_spk

    async def api_voices(self, request):
        """List voices from past recordings: those judged to be the same person are **grouped into one entry** (not listed per session). Computed on the fly and cached to speakers.json."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self.is_admin(request):
            return web.json_response({"error": "Only administrators can manage the voiceprint library"}, status=403)
        import voiceprint
        root = self._records_root()
        key = self._req_user_key(request)
        spk = self._voice_embedder()
        lib = voiceprint.load_library(root, key)
        cluster_th = self.cfg["speaker"].get("cluster_threshold", 0.35)

        def build():
            raw, recognized = [], {}
            for name in sorted(os.listdir(root), reverse=True):
                d = os.path.join(root, name)
                if not os.path.isdir(d) or not os.path.exists(os.path.join(d, "audio.wav")):
                    continue
                data = voiceprint.extract_session_voices(d, spk.embed)
                for sp in (data or {}).get("speakers", []):
                    matched, _ = voiceprint.best_match(sp.get("embedding") or [], lib, spk.vp_threshold)
                    if matched:   # already in the library -> put under "recognized", no longer listed as pending labeling
                        recognized[matched["name"]] = recognized.get(matched["name"], 0) + 1
                    else:
                        raw.append({"sid": name, "idx": sp["idx"], "seconds": sp.get("seconds", 0),
                                    "name": sp.get("name", ""), "sample_start": sp.get("sample_start", 0),
                                    "embedding": sp.get("embedding") or []})
            clusters = []
            for cl in voiceprint.cluster_voices(raw, cluster_th):
                rep = max(cl["members"], key=lambda m: m.get("seconds", 0))   # use the longest segment as the representative (for preview/name)
                clusters.append({
                    "sid": rep["sid"], "idx": rep["idx"], "sample_start": rep.get("sample_start", 0),
                    "name": rep.get("name", ""), "seconds": cl["seconds"],
                    "count": len(cl["members"]),
                    "sessions": len({m["sid"] for m in cl["members"]}),
                    "embedding": cl["centroid"],
                })
            return clusters, recognized

        clusters, recognized = await asyncio.get_running_loop().run_in_executor(None, build)
        return web.json_response({
            "clusters": clusters,
            "recognized": [{"name": k, "count": v} for k, v in recognized.items()],
            "library": [{"id": v["id"], "name": v["name"]} for v in lib],
        })

    async def api_voiceprints(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self.is_admin(request):
            return web.json_response({"error": "Only administrators can manage the voiceprint library"}, status=403)
        import voiceprint
        lib = voiceprint.load_library(self._records_root(), self._req_user_key(request))
        return web.json_response({"voiceprints": [{"id": v["id"], "name": v["name"]} for v in lib]})

    async def api_voiceprint_add(self, request):
        """Save a voice into the library and name it. body: {name, embedding} (the merged cluster center, preferred) or {name, sid, idx}."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self.is_admin(request):
            return web.json_response({"error": "Only administrators can manage the voiceprint library"}, status=403)
        key = self._req_user_key(request)
        from privacy import consent as privacy_consent
        has_consent = (
            bool(self.cfg.get("speaker", {}).get("enabled", False))
            if key == "owner"
            else bool(key and privacy_consent.has_consent(key, "voiceprint"))
        )
        if not has_consent:
            return web.json_response(
                {"error": "Explicit voiceprint consent is required before enrollment."},
                status=403,
            )
        import voiceprint
        try:
            m = await request.json()
            name = str(m.get("name") or "").strip()
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        if not name:
            return web.json_response({"error": "Please provide a name"}, status=400)
        root = self._records_root()
        emb = m.get("embedding")
        if isinstance(emb, list) and len(emb) >= 8:
            vid = voiceprint.upsert_voice(root, name, emb, key=key)
            return web.json_response({"ok": True, "id": vid, "name": name})
        # fallback: fetch on the fly by sid/idx
        try:
            sid = os.path.basename(str(m["sid"])); idx = int(m["idx"])
        except Exception:
            return web.json_response({"error": "Invalid parameters, requires embedding or sid/idx"}, status=400)
        data = voiceprint.extract_session_voices(os.path.join(root, sid), self._voice_embedder().embed)
        sp = next((x for x in (data or {}).get("speakers", []) if x.get("idx") == idx), None)
        if not sp:
            return web.json_response({"error": "Voiceprint not found"}, status=404)
        vid = voiceprint.upsert_voice(root, name, sp["embedding"], key=key)
        return web.json_response({"ok": True, "id": vid, "name": name})

    async def api_voiceprint_delete(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self.is_admin(request):
            return web.json_response({"error": "Only administrators can manage the voiceprint library"}, status=403)
        import voiceprint
        voiceprint.remove_voice(self._records_root(), request.match_info["id"],
                                key=self._req_user_key(request))
        return web.json_response({"ok": True})

    # ---------- timetable (weekly recurring classes, stored in schedule.json, for calendar import) ----------
    def _schedule_file(self, request):
        """Timetables are isolated per account: one schedule_<account>.json per account; the global token reuses the old schedule.json."""
        key = self._owner_key(request)
        if key in (None, "", "owner"):
            return os.path.join(self._records_root(), "schedule.json")
        import voiceprint
        return os.path.join(self._records_root(), f"schedule_{voiceprint._key_id(key)}.json")

    # ---------- per-account small storage: tags, settings (all follow the account, stored on the server) ----------
    def _account_file(self, request, base):
        key = self._owner_key(request)
        if key in (None, "", "owner"):
            return os.path.join(self._records_root(), f"{base}.json")
        import voiceprint
        return os.path.join(self._records_root(), f"{base}_{voiceprint._key_id(key)}.json")

    def _read_account_json(self, request, base, default):
        p = self._account_file(request, base)
        if not os.path.exists(p):
            return default
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _write_account_json(self, request, base, data):
        with open(self._account_file(request, base), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    async def api_get_tags(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        return web.json_response({"tags": self._read_account_json(request, "tags", None)})

    async def api_save_tags(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            tags = list((await request.json()).get("tags") or [])
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        self._write_account_json(request, "tags", tags)
        return web.json_response({"ok": True, "count": len(tags)})

    async def api_get_settings(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        return web.json_response({"settings": self._read_account_json(request, "settings", None)})

    async def api_save_settings(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            settings = dict((await request.json()).get("settings") or {})
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        self._write_account_json(request, "settings", settings)
        return web.json_response({"ok": True})

    async def api_get_schedule(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        p = self._schedule_file(request)
        if not os.path.exists(p):
            return web.json_response({"events": []})
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            return web.json_response({"events": list(data.get("events") or [])})
        except Exception:
            return web.json_response({"events": []})

    async def api_save_schedule(self, request):
        """Store dated course events (not weekly-recurring). The frontend has already computed this week's dates and sends them,
        saving by overwriting the whole table -- accumulation/dedup is merged by the frontend and sent as one full payload."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            m = await request.json()
            events = list(m.get("events") or [])
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        with open(self._schedule_file(request), "w", encoding="utf-8") as f:
            json.dump({"events": events, "at": time.strftime("%Y-%m-%d %H:%M:%S")},
                      f, ensure_ascii=False, indent=2)
        return web.json_response({"ok": True, "count": len(events)})

    # ---------- course (a collection of same-named sessions) AI analysis: summary / exam points / mock paper ----------
    def _course_session_ids(self, name, request=None):
        root = self._records_root()
        me = self._owner_id(request) if request is not None else None
        su = self._is_super(request) if request is not None else True
        out = []
        if not os.path.isdir(root):
            return out
        for d in sorted(os.listdir(root), reverse=True):
            mp = os.path.join(root, d, "meta.json")
            if not os.path.isfile(mp):
                continue
            try:
                meta = json.load(open(mp, encoding="utf-8"))
            except Exception:
                continue
            if not su and meta.get("owner") != me:   # isolation: course analysis only aggregates your own sessions
                continue
            title = meta.get("title")
            if not title:
                m = re.match(r"^\d{4}-\d{2}-\d{2}_\d{4}_(.+)$", d)
                title = m.group(1) if m else d
            if course_base_name(title) == name:
                out.append(d)
        return out

    def _session_ids_by_tag(self, tag, request=None):
        """Aggregate by subject tag: select sessions whose meta.tags (a list) contain the tag; isolation same as _course_session_ids."""
        root = self._records_root()
        me = self._owner_id(request) if request is not None else None
        su = self._is_super(request) if request is not None else True
        out = []
        if not os.path.isdir(root):
            return out
        for d in sorted(os.listdir(root), reverse=True):
            mp = os.path.join(root, d, "meta.json")
            if not os.path.isfile(mp):
                continue
            try:
                meta = json.load(open(mp, encoding="utf-8"))
            except Exception:
                continue
            if not su and meta.get("owner") != me:   # isolation: only aggregate your own sessions
                continue
            tags = meta.get("tags")
            if isinstance(tags, list) and tag in tags:
                out.append(d)
        return out

    def _course_text(self, name, request=None, cap=45000, tag=None):
        sids = (self._session_ids_by_tag(tag, request) if tag
                else self._course_session_ids(name, request))
        parts, boards = [], []
        for sid in sids:
            _, ls = self._load_lines(sid)
            if ls:
                parts.append("\n".join(l.get("text", "") for l in ls))
            try:
                from board import board_content
                bc = board_content(self._session_dir(sid), self.cfg, local_only=True)
                if bc and bc.strip():
                    boards.append(bc)
            except Exception:
                pass
        text = "\n\n".join(parts)[:cap]
        if boards:
            text += ("\n\n[Below is whiteboard/slide OCR content across sessions for this course]\n"
                     + "\n".join(boards)[:12000])
        return text, len(sids)

    def _attach_exam_refs(self, name, result, request=None, tag=None):
        """For each exam point, find related sentences in this course's recordings (which session/timestamp/second), so the frontend can click to jump-play.
        In tag mode, take sessions under the tag; otherwise take same-named sessions."""
        stop = set(["the", "and", "or", "in", "on", "at", "to", "for", "of", "with", "by", "from"])
        def cands(pt):
            s = "".join(c for c in (pt or "") if "\u4e00" <= c <= "\u9fff")
            gs = set()
            for n in (3, 2):
                for i in range(len(s) - n + 1):
                    g = s[i:i + n]
                    if not (set(g) & stop):
                        gs.add(g)
            return gs
        # collect ordered sentences per session (for forward-joining sentences)
        sess = {}
        sids = (self._session_ids_by_tag(tag, request) if tag
                else self._course_session_ids(name, request))
        for sid in sids:
            _, ls = self._load_lines(sid)
            sess[sid] = ls or []
        ENDERS = "。！？!?…"
        for p in result.get("points", []):
            cs = cands(p.get("name", ""))
            scored = []
            for sid, ls in sess.items():
                for idx, l in enumerate(ls):
                    txt = l.get("text", "")
                    sc = sum(len(g) for g in cs if g in txt)
                    if sc > 0:
                        sc += min(len(txt), 40) * 0.05   # slightly prefer information-rich sentences, don't always pick fragments
                        scored.append((sc, sid, idx))
            scored.sort(key=lambda x: -x[0])
            refs, seen = [], set()
            for sc, sid, idx in scored:
                ls = sess[sid]
                # join forward from the matched sentence until sentence-ending punctuation / 4 sentences / 70 characters
                parts, j = [], idx
                while j < len(ls) and j < idx + 4:
                    t = ls[j].get("text", "")
                    parts.append(t)
                    if (t and t[-1] in ENDERS) or sum(len(x) for x in parts) > 70:
                        break
                    j += 1
                start = ls[idx].get("start", 0)
                key = (sid, round(start, 1))
                if key in seen:
                    continue
                seen.add(key)
                refs.append({"sid": sid, "ts": ls[idx].get("ts", ""),
                             "start": round(start, 2), "text": "".join(parts)})
                if len(refs) >= 3:
                    break
            p["refs"] = refs
        return result

    def _course_cache_path(self, name, kind, request=None, tag=None):
        d = os.path.join(self._records_root(), "course_cache")
        os.makedirs(d, exist_ok=True)
        # tag-based aggregation uses a separate cache key (tag_ prefix) to avoid colliding with the same-named course cache
        base = f"tag_{tag}" if tag else name
        safe = re.sub(r"[\\/:*?\"<>|]", "_", base)
        # the cache is also partitioned by account, so one account's course-analysis results aren't read by another
        key = self._owner_key(request) if request is not None else "owner"
        import voiceprint
        who = "owner" if key in (None, "", "owner") else voiceprint._key_id(key)
        return os.path.join(d, f"{who}__{safe}.{kind}.json")

    async def _course_ai(self, request, kind, fn):
        """kind: summary/exam/mock; fn: the corresponding generator function in course.py. With file caching."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        ds = DeepSeek(self.cfg)
        if ds.provider != "ollama" or not ds.is_local:
            return web.json_response({"error": "Course intelligence requires loopback Ollama"}, status=503)
        if not ds.ready:
            return web.json_response({"error": "DeepSeek key is not configured"}, status=400)
        try:
            m = await request.json()
            name = (m.get("name") or "").strip()
            tag = (m.get("tag") or "").strip()   # if tag is given, aggregate by subject tag; otherwise by same-named course
            refresh = bool(m.get("refresh"))
            ai_only = bool(m.get("ai_only"))   # with no recordings, let the AI generate from just the course name/tag
            lang = m.get("lang") or "en"   # UI language for the generated text
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        if not name and not tag:
            return web.json_response({"error": "Missing course name or tag"}, status=400)
        label = tag or name   # used as the subject name for the AI / the title in the cache and prompt
        cache = self._course_cache_path(name, f"{kind}_{lang}", request, tag=tag or None)   # cache per language
        if not refresh and os.path.exists(cache):
            try:
                return web.json_response(json.load(open(cache, encoding="utf-8")))
            except Exception:
                pass
        text, n = await asyncio.get_running_loop().run_in_executor(
            None, self._course_text, name, request, 45000, tag or None)
        if not text.strip():
            if not ai_only:
                # no transcript: tell the frontend it can use "pure-AI one-click generation" instead of just erroring
                return web.json_response({"no_transcript": True})
            if tag:
                content = (f"No lecture recordings found under tag '{tag}'. Complete the task based strictly on standard syllabus, key concepts, and exam topics for this subject.")
            else:
                content = (f"No lecture recordings found for course '{name}'. Complete the task based strictly on standard syllabus, key concepts, and exam topics for this course.")
            n = 0
        else:
            content = text
        try:
            result = await self._run_academic_job(ds, fn, content, label, ds, lang)
        except web.HTTPServiceUnavailable as exc:
            return web.json_response({"error": exc.reason}, status=503)
        except Exception as e:
            return web.json_response({"error": f"AI generation failed: {e}"}, status=500)
        if kind == "exam" and n > 0:
            result = self._attach_exam_refs(name, result, request, tag=tag or None)
        result["sessions"] = n
        result["ai_only"] = (n == 0)
        result["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            json.dump(result, open(cache, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        except Exception:
            pass
        return web.json_response(result)

    def _course_grounded_inputs(self, name, tag, file_ids, request):
        from class_files import load_materials
        from course_grounding import syllabus_text
        from syllabus import load_syllabus

        sessions = self._session_ids_by_tag(tag, request) if tag else self._course_session_ids(name, request)
        lectures, board_signatures = [], []
        for sid in reversed(sessions):
            if not self._owns_session(request, sid):
                continue
            directory, lines = self._load_lines(sid)
            if not directory or not lines:
                continue
            try:
                with open(os.path.join(directory, "meta.json"), encoding="utf-8") as handle:
                    metadata = json.load(handle)
            except (OSError, ValueError):
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            lectures.append({"sid": sid, "title": str(metadata.get("title") or sid), "lines": lines,
                             "directory": directory})
            shots = os.path.join(directory, "shots")
            if os.path.isdir(shots):
                with os.scandir(shots) as entries:
                    for entry in entries:
                        if entry.is_file() and entry.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                            board_signatures.append([sid, entry.name, entry.stat().st_mtime_ns])
        inventory = self._read_account_json(request, "class_files", []) or []
        authorized = {entry.get("id") for entry in inventory if isinstance(entry, dict)}
        if any(identifier not in authorized for identifier in file_ids):
            raise PermissionError("An attached course material file is not accessible")
        materials = load_materials(self._class_files_dir(request), file_ids, inventory)
        supporting = [{"source_type": "document", "file_id": item["id"], "label": item["name"], "text": item["text"]}
                      for item in materials]
        syllabus = load_syllabus(self._records_root(), tag or name)
        if syllabus:
            supporting.append({"source_type": "syllabus", "label": tag or name,
                               "text": syllabus_text(syllabus)[:6000]})
        return lectures, supporting, sorted(board_signatures)

    async def _academic_course_sources(self, body, request):
        name, tag = str(body.get("name") or "").strip(), str(body.get("tag") or "").strip()
        file_ids = body.get("file_ids") or []
        if (not (name or tag) or max(len(name), len(tag)) > 160 or not isinstance(file_ids, list)
                or len(file_ids) > 4 or any(not isinstance(item, str) or not re.fullmatch(r"[\w-]+", item)
                                           for item in file_ids)):
            raise ValueError("Specify a course or subject and up to four document IDs")
        sources = await asyncio.to_thread(
            self._course_grounded_inputs, name, tag, list(dict.fromkeys(file_ids)), request)
        return name, tag, sources

    async def _course_grounded(self, request, kind):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
            language = summary_language(body.get("lang"))
            name, tag, (lectures, supporting, board_signatures) = await self._academic_course_sources(body, request)
        except PermissionError as exc:
            return web.json_response({"error": str(exc)}, status=403)
        except (ValueError, TypeError, AttributeError, OSError) as exc:
            return web.json_response({"error": f"Unable to resolve course sources: {exc}"}, status=400)
        if not lectures and (kind == "summary" or not supporting):
            return web.json_response({"no_transcript": True, "practice_only": kind == "mock"})
        ds = DeepSeek(self.cfg)
        cache = self._course_cache_path(name, f"grounded_v1_{kind}_{language}", request, tag=tag or None)
        fingerprint = hashlib.sha256(json.dumps([ds.model, lectures, supporting, board_signatures],
                                                ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if not body.get("refresh"):
            try:
                with open(cache, encoding="utf-8") as handle:
                    stored = json.load(handle)
                if stored.get("fingerprint") == fingerprint and isinstance(stored.get("result"), dict):
                    return web.json_response(stored["result"])
            except (OSError, ValueError, AttributeError):
                pass
        if ds.provider != "ollama" or not ds.is_local or not ds.ready:
            return web.json_response({"error": "Course intelligence requires available loopback Ollama"}, status=503)

        def generate():
            from board import board_content
            from course_grounding import course_summary, practice_paper

            sources = list(supporting)
            for lecture in lectures:
                content = board_content(lecture["directory"], self.cfg, local_only=True)
                if content:
                    sources.append({"source_type": "whiteboard_ocr", "sid": lecture["sid"],
                                    "label": lecture["title"], "text": content})
            return (course_summary(lectures, sources, tag or name, ds, language) if kind == "summary"
                    else practice_paper(lectures, sources, ds))

        try:
            result = await self._run_academic_job(ds, generate)
            result.update(sessions=len(lectures), at=time.strftime("%Y-%m-%d %H:%M:%S"))
            self._save_study_cache(cache, fingerprint, result)
        except web.HTTPServiceUnavailable as exc:
            return web.json_response({"error": exc.reason}, status=503)
        except (ValueError, OSError) as exc:
            return web.json_response({"error": f"Course generation failed: {exc}"}, status=502)
        return web.json_response(result)

    async def api_course_summary(self, request):
        return await self._course_grounded(request, "summary")

    async def api_course_exam(self, request):
        from course import predict_exam
        return await self._course_ai(request, "exam", predict_exam)

    async def api_course_mock(self, request):
        return await self._course_grounded(request, "mock")

    # ---------- audio playback ----------
    @staticmethod
    def _ensure_wav_seekable(p):
        """For streamed/abnormally-interrupted WAVs, the header's data size is often 0, so the browser can't read the duration and the seek bar won't move.
        Backfill the RIFF and data size fields in the standard 44-byte header from the actual file size (only when they clearly don't match)."""
        try:
            import struct
            size = os.path.getsize(p)
            if size < 44:
                return
            with open(p, "r+b") as f:
                h = f.read(44)
                if h[:4] != b"RIFF" or h[8:12] != b"WAVE" or h[36:40] != b"data":
                    return  # non-standard 44-byte header, leave it alone
                riff = struct.unpack("<I", h[4:8])[0]
                data = struct.unpack("<I", h[40:44])[0]
                real_riff, real_data = size - 8, size - 44
                if data == real_data and riff == real_riff:
                    return  # the header is fine
                f.seek(4);  f.write(struct.pack("<I", real_riff))
                f.seek(40); f.write(struct.pack("<I", real_data))
        except Exception:
            pass

    async def api_audio(self, request):
        """Serve audio.wav in Range segments -- without Range support the seek bar won't move,
        and on phones the whole tens of megabytes downloads before playback even starts."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self._owns_session(request, request.match_info["sid"]):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        p = os.path.join(self._session_dir(request.match_info["sid"]), "audio.wav")
        dl = request.query.get("download")
        # prefer letting the browser pull directly from OSS (OSS supports Range, and audio is usually offloaded to OSS with the local copy deleted);
        # fall back to local if not on OSS; only 404 if neither has it.
        url = self._oss_url(p, disposition=(dl or None))
        if url:
            return web.HTTPFound(url)
        if not os.path.exists(p):
            return web.json_response({"error": "No audio recording found for this session"}, status=404)
        self._ensure_wav_seekable(p)   # fix a broken header (data size=0) first, or the browser can't read the duration
        headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600"}
        if dl:
            headers["Content-Disposition"] = "attachment"
        return web.FileResponse(p, headers=headers)

    # ---------- full-text search ----------
    def _reindex_all(self):
        root = self._records_root()
        if not os.path.isdir(root):
            return 0
        def gen():
            for name in os.listdir(root):
                p = os.path.join(root, name, "transcript.jsonl")
                if not os.path.isfile(p):
                    continue
                # edited lines must be searchable too, so the index holds the result after edits are applied
                d, lines = self._load_lines(name)
                if not lines:
                    continue
                ep = os.path.join(root, name, "edits.jsonl")
                mtime = os.path.getmtime(p) + (os.path.getmtime(ep) if os.path.exists(ep) else 0)
                yield name, mtime, lines
        return self.lib.reindex(gen())

    async def api_search(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        q = request.query.get("q", "")
        limit = min(int(request.query.get("limit", 50)), 200)
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._reindex_all)
        # data isolation: the FTS index is global, so a non-super caller must constrain the query
        # to their own sessions **before** ORDER BY rank + LIMIT -- otherwise other users' higher-
        # ranked hits fill the limit and the caller loses their own genuine matches.
        if self._is_super(request):
            results, total = await loop.run_in_executor(None, self.lib.search, q, limit)
        else:
            me = self._owner_id(request)
            owned = [r["sid"] for r in recordings_db.list_recordings(owner=me, superuser=False)]
            results, total = await loop.run_in_executor(None, self.lib.search, q, limit, owned)
        # fill in the course name and date; the frontend groups by session
        meta_cache = {}
        for r in results:
            if r["sid"] not in meta_cache:
                mp = os.path.join(self._session_dir(r["sid"]), "meta.json")
                m = {}
                if os.path.exists(mp):
                    try:
                        with open(mp, encoding="utf-8") as f:
                            m = json.load(f)
                    except Exception:
                        m = {}
                meta_cache[r["sid"]] = m
            m = meta_cache[r["sid"]]
            r["title"] = m.get("title") or re.sub(r"^\d{4}-\d{2}-\d{2}_\d{4}_?", "", r["sid"]) or r["sid"]
            r["date"] = r["sid"][:10]
        return web.json_response({"results": results, "total": total, "q": q})

    # ---------- review: flashcards / self-quiz / follow-up questions ----------
    async def _lines_for(self, body):
        sid = body.get("sid")
        if sid:
            _, lines = self._load_lines(sid)
            return lines or []
        lines = body.get("lines")
        return lines if isinstance(lines, list) else []

    @staticmethod
    def _study_fingerprint(lines, adapter):
        payload = json.dumps([2, adapter.provider, adapter.model,
                              [[line.get(key) for key in ("id", "ts", "start", "text")]
                               for line in lines if isinstance(line, dict)]], ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _save_study_cache(path, fingerprint, result):
        pending = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(path),
                                             delete=False) as handle:
                pending = handle.name
                json.dump({"fingerprint": fingerprint, "result": result}, handle, ensure_ascii=False)
            os.replace(pending, path)
            pending = None
        finally:
            if pending is not None:
                os.unlink(pending)

    async def api_study(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "Request body is not valid JSON"}, status=400)
        mode = body.get("mode", "flashcards")
        if mode not in ("flashcards", "quiz"):
            return web.json_response({"error": "mode must be flashcards or quiz"}, status=400)
        if body.get("sid") and not self._owns_session(request, body["sid"]):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        lines = await self._lines_for(body)
        if not lines:
            return web.json_response({"error": "No transcription content for this session"}, status=400)
        ds = DeepSeek(self.cfg)
        sid = body.get("sid")
        path = os.path.join(self._session_dir(sid), f"study-{mode}.json") if sid else None
        fingerprint = self._study_fingerprint(lines, ds) if path else None
        if path and not body.get("refresh"):
            try:
                with open(path, encoding="utf-8") as handle:
                    cached = json.load(handle)
                if cached.get("fingerprint") == fingerprint and isinstance(cached["result"].get(mode), list):
                    return web.json_response(cached["result"])
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                pass
        if body.get("cached_only"):
            return web.json_response({mode: []})
        if not ds.ready:
            return web.json_response({"error": ds.unavailable_reason}, status=503)
        job_id = body.get("job_id")
        job = None
        if job_id is not None:
            if not isinstance(job_id, str) or not re.fullmatch(r"[a-f0-9]{32}", job_id):
                return web.json_response({"error": "Invalid study job ID"}, status=400)
            if self._study_jobs:
                return web.json_response({"error": "A study job is already running"}, status=503)
            job = {"owner": self._owner_id(request), "cancel": threading.Event(),
                   "progress": {"status": "running", "requested": 0, "accepted": 0}}
            self._study_jobs[job_id] = job

        def run_study():
            if job is None:
                return ds.study(lines, mode, body.get("title"))
            def progress(snapshot):
                job["progress"] = snapshot
            return ds.study(lines, mode, body.get("title"), on_progress=progress, is_cancelled=job["cancel"].is_set)

        try:
            out = await self._run_academic_job(ds, run_study)
        except web.HTTPServiceUnavailable as exc:
            return web.json_response({"error": exc.reason}, status=503)
        except Exception as e:
            return web.json_response({"error": f"Study generation failed: {e}"}, status=502)
        finally:
            if job is not None:
                job["cancel"].set()
                self._study_jobs.pop(job_id, None)
        generation = out.get("generation", {})
        if not out.get(mode):
            reason = ("No eligible distinct concepts were found" if generation.get("requested") == 0
                      else "No grounded items passed validation; retry or choose a different transcript")
            return web.json_response({"error": reason, "generation": generation}, status=422)
        if generation.get("status") == "cancelled":
            return web.json_response(out)
        if path:
            try:
                self._save_study_cache(path, fingerprint, out)
            except OSError:
                return web.json_response({"error": "Generated study material could not be saved"}, status=500)
        return web.json_response(out)

    async def api_study_job(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        job = self._study_jobs.get(request.match_info["job_id"])
        if not job or job["owner"] != self._owner_id(request):
            return web.json_response({"error": "Study job not found"}, status=404)
        if request.method == "DELETE":
            job["cancel"].set()
        return web.json_response({**job["progress"], "cancellation_requested": job["cancel"].is_set()})

    async def api_ask(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
            question = str(body["question"]).strip()
        except Exception:
            return web.json_response({"error": "Missing question parameter"}, status=400)
        if not question:
            return web.json_response({"error": "Question cannot be empty"}, status=400)
        if body.get("sid") and not self._owns_session(request, body["sid"]):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        references = None
        title = body.get("title")
        if body.get("name") or body.get("tag") or "file_ids" in body:
            if body.get("sid") or body.get("lines"):
                return web.json_response({"error": "Choose either a lecture or a course for this question"}, status=400)
            try:
                from course_grounding import course_evidence
                name, tag, (lectures, supporting, _) = await self._academic_course_sources(body, request)
                lines, references = course_evidence(lectures, supporting)
                title = tag or name
            except PermissionError as exc:
                return web.json_response({"error": str(exc)}, status=403)
            except (ValueError, TypeError, AttributeError, OSError) as exc:
                return web.json_response({"error": str(exc)}, status=400)
        else:
            lines = await self._lines_for(body)
        if not lines:
            return web.json_response({"error": "No transcription content for this session"}, status=400)
        ds = DeepSeek(self.cfg)
        if not ds.is_local:
            return web.json_response({"error": "Lecture tutor requires local inference"}, status=503)
        if not ds.ready:
            return web.json_response({"error": ds.unavailable_reason}, status=503)
        try:
            out = await self._run_academic_job(ds, ds.ask, lines, question, body.get("history"), title, references)
        except web.HTTPServiceUnavailable as exc:
            return web.json_response({"error": exc.reason}, status=503)
        except Exception as e:
            return web.json_response({"error": f"DeepSeek call failed: {e}"}, status=502)
        return web.json_response(out)

    # ---------- blackboard screenshots ----------
    async def api_shot_add(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this session"}, status=403)
        if not os.path.isdir(self._session_dir(sid)):
            return web.json_response({"error": "Record not found"}, status=404)
        try:
            body = await request.json()
            data_url = body["image"]
            at = float(body.get("at", 0))
        except Exception:
            return web.json_response({"error": "Requires image (data URL) and at (seconds)"}, status=400)
        m = re.match(r"^data:image/(\w+);base64,(.+)$", data_url, re.S)
        if not m:
            return web.json_response({"error": "image must start with data:image/...;base64,"}, status=400)
        import base64
        ext = "jpg" if m.group(1).lower() in ("jpeg", "jpg") else m.group(1).lower()
        try:
            raw = base64.b64decode(m.group(2))
        except Exception:
            return web.json_response({"error": "Image decode failed"}, status=400)
        item = self.lib.add_shot(sid, at, raw, ext, body.get("note", ""))
        # <img> can't send an X-Token header, so carry the caller's token in the image URL (see api_shot_file)
        item["url"] = f"/api/shot/{sid}/{item['file']}?token={self._req_token(request)}"
        return web.json_response(item)

    async def api_shots(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        tok = self._req_token(request)   # carry the token in each image URL (<img> can't send a header)
        shots = [{**s, "url": f"/api/shot/{sid}/{s['file']}?token={tok}"} for s in self.lib.shots(sid)]
        return web.json_response({"shots": shots})

    async def api_shot_file(self, request):
        # Board screenshots are private data. An <img> tag can't send an X-Token header, so the token
        # rides in the query string (see api_shots); we still require a valid token AND session ownership
        # here -- the filename (shot_001.jpg) and the sid are guessable, so path secrecy is NOT a guard.
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = os.path.basename(request.match_info["sid"])
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to this image"}, status=403)
        name = os.path.basename(request.match_info["file"])
        p = os.path.join(self.lib.shots_dir(sid), name)
        if not os.path.isfile(p):
            return web.json_response({"error": "Image not found"}, status=404)
        url = self._oss_url(p)
        if url:
            return web.HTTPFound(url)
        # blackboard image content never changes (the filename is the content), so cache hard -- but
        # PRIVATE (the URL carries a per-user token; never let a shared proxy serve it to someone else).
        return web.FileResponse(p, headers={
            "Cache-Control": "private, max-age=31536000, immutable"})

    async def api_shot_delete(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        ok = self.lib.delete_shot(request.match_info["sid"], request.match_info["shot"])
        return web.json_response({"ok": ok})

    async def api_shot_note(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        body = await request.json()
        s = self.lib.update_shot(request.match_info["sid"], request.match_info["shot"],
                                 body.get("note", ""))
        return web.json_response(s or {"error": "Image not found"}, status=200 if s else 404)

    # ---------- course grouping / term list / correction list ----------
    async def api_courses(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        me, su = self._owner_id(request), self._is_super(request)
        courses = [c for c in self.lib.courses() if su or c.get("owner") == me]
        my_cids = {c["id"] for c in courses}
        assign = {sid: cid for sid, cid in self.lib.load()["assign"].items() if cid in my_cids}
        return web.json_response({"courses": courses, "assign": assign})

    async def api_course_create(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        body = await request.json()
        return web.json_response(self.lib.add_course(body.get("name"), owner=self._owner_id(request)))

    def _owns_course(self, request, cid):
        if self._is_super(request):
            return True
        return self.lib.course_owner(cid) == self._owner_id(request)

    async def api_course_update(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self._owns_course(request, request.match_info["cid"]):
            return web.json_response({"error": "Access denied to modify this course"}, status=403)
        body = await request.json()
        c = self.lib.update_course(request.match_info["cid"], body)
        return web.json_response(c or {"error": "Course not found"}, status=200 if c else 404)

    async def api_course_delete(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        if not self._owns_course(request, request.match_info["cid"]):
            return web.json_response({"error": "Access denied to delete this course"}, status=403)
        self.lib.delete_course(request.match_info["cid"])
        return web.json_response({"ok": True})

    async def api_assign_course(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        # you can only assign your own sessions to your own courses (sid ownership is already blocked by the isolate middleware; this also blocks course_id)
        body = await request.json()
        cid = body.get("course_id")
        if cid and not self._owns_course(request, cid):
            return web.json_response({"error": "Access denied to use this course"}, status=403)
        self.lib.assign(request.match_info["sid"], cid)
        # sync the course assignment into PG (course_id; unassigning writes an empty string to clear it)
        try:
            recordings_db.upsert_recording(
                os.path.basename(request.match_info["sid"]),
                course_id=cid if cid else "")
        except Exception:
            traceback.print_exc()
        return web.json_response({"ok": True})

    async def api_set_tags(self, request):
        """Set/replace a session's subject tags (manual tagging + backfilling tags on old recordings).
        Only the session owner (or the global token) can change them; tags are written into meta.json and PG's meta jsonb,
        so /api/sessions picks them up automatically and tag-based aggregation sources from them too."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        d = self._session_dir(sid)
        if not os.path.isdir(d):
            return web.json_response({"error": "Record not found"}, status=404)
        if not self._owns_session(request, sid):        # you can only tag your own sessions
            return web.json_response({"error": "Access denied to modify this session"}, status=403)
        try:
            body = await request.json()
            raw = body.get("tags") or []
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        cleaned, seen = [], set()
        for t in raw:
            if isinstance(t, str) and t.strip():
                t = t.strip()
                if t not in seen:
                    seen.add(t)
                    cleaned.append(t)
        mp = os.path.join(d, "meta.json")
        try:
            with open(mp, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            meta = {}
        meta["tags"] = cleaned
        tmp = mp + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        os.replace(tmp, mp)
        # sync into PG: the meta jsonb is the read source for /api/sessions, so write back the whole meta
        try:
            recordings_db.upsert_recording(os.path.basename(sid), meta=meta)
        except Exception:
            traceback.print_exc()
        return web.json_response({"ok": True, "tags": cleaned})

    async def api_rename_session(self, request):
        """Rename a recorded session's title (written to meta.json + PG's meta jsonb, so /api/sessions and every
        title display pick it up). Owner-only."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        sid = request.match_info["sid"]
        d = self._session_dir(sid)
        if not os.path.isdir(d):
            return web.json_response({"error": "Record not found"}, status=404)
        if not self._owns_session(request, sid):
            return web.json_response({"error": "Access denied to modify this session"}, status=403)
        try:
            body = await request.json()
            title = (body.get("title") or "").strip()
        except Exception:
            return web.json_response({"error": "Invalid parameters"}, status=400)
        if not title:
            return web.json_response({"error": "Name cannot be empty"}, status=400)
        mp = os.path.join(d, "meta.json")
        try:
            with open(mp, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            meta = {}
        meta["title"] = title
        tmp = mp + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        os.replace(tmp, mp)
        try:
            recordings_db.upsert_recording(os.path.basename(sid), meta=meta)
        except Exception:
            traceback.print_exc()
        return web.json_response({"ok": True, "title": title})

    # ---------- sharing: generate a read-only link ----------
    def _shares_path(self):
        return os.path.join(self._records_root(), "shares.json")

    def _load_shares(self):
        p = self._shares_path()
        if not os.path.exists(p):
            return {}
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_shares(self, data):
        os.makedirs(self._records_root(), exist_ok=True)
        with open(self._shares_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    async def api_share(self, request):
        """Generate a read-only share link for a session. Whoever has the link needs no token,
        but **can only view this one session's text** -- no recording, no other sessions, no editing."""
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        try:
            body = await request.json()
        except Exception:
            body = {}
        sid = body.get("sid")
        if not sid or not os.path.isdir(self._session_dir(sid)):
            return web.json_response({"error": "Record not found"}, status=404)
        if not self._owns_session(request, sid):        # you can only share your own sessions
            return web.json_response({"error": "Access denied to share this session"}, status=403)

        shares = self._load_shares()
        # reuse an existing share for the same session, don't mint a new link on every click
        for k, v in shares.items():
            if v.get("sid") == sid and not v.get("revoked"):
                return web.json_response({"id": k, **v})
        import secrets
        key = secrets.token_urlsafe(8)
        shares[key] = {"sid": sid, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "allow_download": bool(body.get("allow_download", True)),
                       "revoked": False}
        self._save_shares(shares)
        return web.json_response({"id": key, **shares[key]})

    async def api_share_list(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        # Only your own shares: keep those whose underlying session you own. _owns_session returns
        # True for the global-token owner, so the machine owner still sees everything.
        shares = self._load_shares()
        mine = {k: v for k, v in shares.items() if self._owns_session(request, v.get("sid"))}
        return web.json_response({"shares": mine})

    async def api_share_revoke(self, request):
        if not self.check_token(request):
            return web.json_response({"error": "Invalid or missing token"}, status=401)
        shares = self._load_shares()
        k = request.match_info["key"]
        if k in shares:
            if not self._owns_session(request, shares[k].get("sid")):   # can only revoke your own share
                return web.json_response({"error": "Access denied to revoke this share"}, status=403)
            shares[k]["revoked"] = True
            self._save_shares(shares)
        return web.json_response({"ok": True})

    async def api_shared(self, request):
        """Read-only access, no token check -- that's the whole point of a share link."""
        shares = self._load_shares()
        s = shares.get(request.match_info["key"])
        if not s or s.get("revoked"):
            return web.json_response({"error": "Share link has expired"}, status=404)
        d, lines = self._load_lines(s["sid"])
        if lines is None:
            return web.json_response({"error": "Record has been deleted"}, status=404)
        meta = {}
        mp = os.path.join(d, "meta.json")
        if os.path.exists(mp):
            with open(mp, encoding="utf-8") as f:
                meta = json.load(f)
        return web.json_response({"sid": s["sid"], "meta": meta, "lines": [Session._public_caption(line) for line in lines],
                                  "allow_download": s.get("allow_download", True)})

    # ---------- startup ----------
    def build(self):
        @web.middleware
        async def cors(request, handler):
            # the web page is served same-origin by this service, so CORS normally isn't needed; kept for development
            # so the frontend running on Vite (localhost:3000) can connect too. Only local origins are allowed.
            if request.method == "OPTIONS":
                resp = web.Response(status=204)
            else:
                resp = await handler(request)
            origin = request.headers.get("Origin", "")
            # allow: local development (localhost) and the native App (capacitor:// / ionic://). The web app is
            # served same-origin from this backend, so it needs no CORS allowance. Every endpoint still requires
            # a session token, so allowing an origin never exposes data on its own.
            allowed = bool(origin) and (
                origin.startswith(("http://localhost", "https://localhost",
                                   "http://127.0.0.1", "https://127.0.0.1"))
                or origin.startswith(("capacitor://", "ionic://")))  # origins bundled into the native App
            if allowed:
                resp.headers["Access-Control-Allow-Origin"] = origin
                resp.headers["Vary"] = "Origin"
                resp.headers["Access-Control-Allow-Headers"] = "content-type, x-token"
                resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
                resp.headers["Access-Control-Max-Age"] = "600"
            return resp

        @web.middleware
        async def guard(request, handler):
            # block locked-out IPs entirely, not even the page
            if self._locked(request):
                self._access_log(request, 429)
                return web.json_response({"error": "Too many attempts. Please try again later."}, status=429)
            # in public mode, even static pages require a token -- otherwise a scanner immediately knows what's running here
            # in public mode static pages require a token too; but login/register/identity-check and read-only sharing must keep a door open,
            # otherwise a new user can't even open the login page to obtain a session token
            _open = ("/api/shared/", "/api/login", "/api/register", "/api/me", "/health")
            if self.public_mode and self.token and not request.path.startswith(_open):
                if not self.check_token(request):
                    self._access_log(request, 401)
                    return web.json_response({"error": "Access token required"}, status=401)
            resp = await handler(request)
            self._access_log(request, getattr(resp, "status", 0))
            return resp

        @web.middleware
        async def isolate(request, handler):
            # data isolation: for any endpoint with {sid} (transcript/audio/blackboard/notes/summary/per-course...),
            # logged-in users can only touch their own sessions; others' sessions get 403. An invalid token is left to downstream to return 401.
            mi = request.match_info
            sid = mi.get("sid") if mi else None
            if sid and self._token_ok(request) and not self._owns_session(request, sid):
                self._access_log(request, 403)
                return web.json_response(
                    {"error": "Access denied to this session (isolated by account)"}, status=403)
            return await handler(request)

        from security import security_headers_middleware

        app = web.Application(middlewares=[guard, cors, isolate, security_headers_middleware],
                              client_max_size=2 * 1024 * 1024 * 1024)   # allow large uploads (meeting file library: PPT/video); nginx set to unlimited

        # /health isn't token-checked: devices rely on it to tell whether the service is up, and it leaks nothing
        health_llm = DeepSeek(self.cfg)

        async def health(request):
            return web.json_response({"ok": True, "needs_token": bool(self.token),
                                      "deepseek": await asyncio.to_thread(lambda: health_llm.ready)})

        async def ai_health(request):
            if not self.check_token(request):
                return web.json_response({"error": "Invalid or missing token"}, status=401)
            if not self.is_admin(request):
                return web.json_response({"error": "Administrator access required"}, status=403)
            available = await asyncio.to_thread(lambda: health_llm.ready)
            configured = self.cfg.get("asr", {})
            workers = [entry["s"].asr for entry in self.sessions.values()
                       if entry.get("s") and entry["s"].running and not entry["s"].streaming]
            return web.json_response({
                "asr": {"configured_provider": configured.get("backend", "whisper"),
                        "configured_model": configured.get("model", "small"),
                        "workers": [{"provider": worker.backend_name,
                                     "loaded": worker.ready,
                                     "device": getattr(worker.backend, "device", None),
                                     "compute_type": getattr(worker.backend, "compute_type", None),
                                     "real_time_factor": round(worker.rtf, 3) if worker.total_audio > 0.5 else None,
                                     "queue_length": worker.backlog} for worker in workers]},
                "llm": {"provider": health_llm.provider, "model": health_llm.model, "available": available},
                "inference_probe": "Run backend/scripts/preflight.py for verified model inference.",
            })

        app.router.add_get("/health", health)
        app.router.add_get("/api/ai/health", ai_health)

        # Modular route registration via backend/routers/
        import routers
        routers.recordings.register_routes(app, self)
        routers.files.register_routes(app, self)
        routers.auth.register_routes(app, self)
        routers.privacy.register_routes(app, self)
        routers.summaries.register_routes(app, self)
        routers.asr.register_routes(app, self)
        routers.timetable.register_routes(app, self)
        routers.admin.register_routes(app, self)
        routers.tags.register_routes(app, self)
        routers.ocr.register_routes(app, self)

        # Optional private extras for this deployment (admin_local.py is not part of the public repo);
        # when the module is absent the app simply runs without those routes.
        try:
            import admin_local
            admin_local.register(app, self)
        except ImportError:
            pass

        # the built web page (phones/tablets open it from here). If not built, skip it, without affecting local use.
        if os.path.isdir(WEBAPP_DIR):
            async def spa(request):
                rel = request.match_info.get("tail", "")
                p = os.path.normpath(os.path.join(WEBAPP_DIR, rel))
                if os.path.isfile(p) and p.startswith(WEBAPP_DIR):
                    # assets/* filenames carry a content hash, so they can be strongly cached forever; everything else (especially index.html) must revalidate
                    # against the origin every time (no-cache), or after shipping a new version the browser stays stuck on the old bundle -- the earlier "rename backfill
                    # updated but didn't take effect on Windows" was exactly this: an old index.html pointing at old JS.
                    if "/assets/" in ("/" + rel.replace(os.sep, "/")):
                        return web.FileResponse(p, headers={
                            "Cache-Control": "public, max-age=31536000, immutable"})
                    return web.FileResponse(p, headers={"Cache-Control": "no-cache"})
                # A missing hashed asset (e.g. a stale chunk after a redeploy, or a client that kept the page
                # open across a deploy) must NOT fall back to index.html: a dynamic import() that receives HTML
                # fails with "'text/html' is not a valid JavaScript MIME type". Return a real 404 so the import
                # fails cleanly; only genuine SPA routes (no file extension) get index.html.
                relp = "/" + rel.replace(os.sep, "/")
                if "/assets/" in relp or os.path.splitext(rel)[1].lower() in (
                        ".js", ".mjs", ".css", ".map", ".json", ".wasm",
                        ".woff", ".woff2", ".ttf", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp"):
                    return web.Response(status=404, text="Not Found")
                return web.FileResponse(os.path.join(WEBAPP_DIR, "index.html"),
                                        headers={"Cache-Control": "no-cache"})
            app.router.add_get("/app", spa)
            app.router.add_get("/app/{tail:.*}", spa)

        # phone/tablet version (Readdy design, with sidebar/bottom nav): deployed under mobile/out, mounted at /m.
        mobile_dir = os.path.normpath(os.path.join(HERE, "..", "..", "mobile", "out"))
        if os.path.isdir(mobile_dir):
            async def spa_m(request):
                rel = request.match_info.get("tail", "")
                p = os.path.normpath(os.path.join(mobile_dir, rel))
                if os.path.isfile(p) and p.startswith(mobile_dir):
                    if "/assets/" in ("/" + rel.replace(os.sep, "/")):
                        return web.FileResponse(p, headers={
                            "Cache-Control": "public, max-age=31536000, immutable"})
                    return web.FileResponse(p, headers={"Cache-Control": "no-cache"})
                return web.FileResponse(os.path.join(mobile_dir, "index.html"),
                                        headers={"Cache-Control": "no-cache"})
            app.router.add_get("/m", spa_m)
            app.router.add_get("/m/{tail:.*}", spa_m)

        # the Word add-in's static files (used only when the Office add-in is installed). On server deployments
        # (headless, with no addin directory) it's skipped, without affecting the web /app.
        if os.path.isdir(ADDIN_DIR):
            app.router.add_static("/", ADDIN_DIR, show_index=True)
        return app


def main():
    app_obj = App()
    # environment variables can override host/port (behind an nginx reverse proxy use LC_HOST=127.0.0.1 LC_PORT=5900
    # to fall back to an internal port, without editing config.json, and rsync won't overwrite it)
    port = int(os.environ.get("LC_PORT") or app_obj.cfg["server"]["port"])
    host = os.environ.get("LC_HOST") or app_obj.cfg["server"].get("host", "0.0.0.0")
    # prefer a proper certificate (acme.sh installs it to certs/live.crt+live.key, for public domains, no browser warning);
    # otherwise fall back to a netcert self-signed one (for LAN/direct-IP access).
    real_crt = os.path.join(HERE, "certs", "live.crt")
    real_key = os.path.join(HERE, "certs", "live.key")
    if os.path.exists(real_crt) and os.path.exists(real_key):
        crt, key, ips = real_crt, real_key, []
        print(f"  Certificate: Valid TLS cert {real_crt}")
    else:
        crt, key, ips = netcert.ensure_cert()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    app = app_obj.build()

    async def on_start(_):
        app_obj.loop = asyncio.get_running_loop()
        asyncio.create_task(app_obj.ticker())
        print("\nClassSync Live Captions service started")
        print(f"  Local Panel: https://localhost:{port}/panel.html")
        if os.path.isdir(WEBAPP_DIR):
            print(f"  Web (Local): https://localhost:{port}/app/course")
            for ip in ips:
                print(f"  Web (LAN):   https://{ip}:{port}/app/course")
            if not ips:
                print("  (LAN IP not detected; verify network connection)")
        else:
            print("  Frontend not built: run npm run build in frontend directory")
            print("      BASE_PATH=/app/ npm run build")
        print(f"  Records Dir: {os.path.normpath(os.path.join(HERE, app_obj.cfg['server']['records_dir']))}")
        print(f"  Listening:   {host}:{port}"
              + (" (LAN accessible)" if host == "0.0.0.0" else " (Local only)"))
        print("  First-time connection may display a self-signed cert warning: choose Proceed/Continue.")
        print("  Close this window to stop the server.\n")

    app.on_startup.append(on_start)

    async def on_shutdown(_):
        await app_obj.shutdown()

    app.on_shutdown.append(on_shutdown)
    try:
        web.run_app(app, host=host, port=port, ssl_context=ctx,
                    print=None, access_log=None)
    except OSError as e:
        # 10048 = WSAEADDRINUSE. The most common cause is a previous instance still running (that black window wasn't closed,
        # or it was started hidden). Don't dump a screenful of traceback; speak plainly.
        if getattr(e, "errno", None) not in (10048, 98):
            raise
        print(f"\nPort {port} is already in use.")
        print("The service may already be running in another terminal window or process.")
        print(f"  * To use existing instance: open https://localhost:{port}/panel.html")
        print("  * To terminate existing process, run:")
        print(f"      Get-Process python | Stop-Process -Force")
        print(f"  * Check listening process: netstat -ano | findstr :{port}")
        print(f"  * Or change server.port in backend/service/config.json to another port.\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
