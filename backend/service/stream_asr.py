# -*- coding: utf-8 -*-
"""Streaming recognition: text appears as you speak (sherpa-onnx streaming zipformer).

How it differs from the default path:
  - Default path (sensevoice/whisper) -- VAD cuts a whole sentence -> the whole
    sentence is handed to the model -> text comes out. Latency = waiting for the
    sentence to finish (up to 8 seconds) + decoding. Accurate, but the text
    arrives late.
  - This path -- audio is fed continuously to the model, which emits the current
    result every 0.2 seconds, so text appears mid-sentence (measured first
    character at 0.6 seconds). Sentence breaks rely on the model's built-in
    endpoint detection.

The trade-offs (know them before choosing):
  - The model itself **outputs no punctuation**; a ct-transformer punctuation
    model fills it in at sentence breaks. That is: the live text you see mid-way
    has no punctuation, only the finalized sentence does.
  - Partial results **change as you speak** (characters shown earlier may get
    corrected later), so only finalized sentences are written into Word and the
    record file; the mid-way ones only scroll by in the console.
  - When there's no pause for a long time, endpoint detection cuts very long
    sentences (a 43-second segment was observed), so we add one more gate here:
    "force a sentence break past max_utterance_s".

The external interface is the same as vad.Segmenter: push(frame) returns an
Utterance or None, except the returned Utterance additionally carries the
recognized .text, so downstream doesn't need to run ASR again.
"""
import os
import sys
import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from vad import Utterance

SR = 16000
HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_ROOT = os.path.normpath(os.path.join(HERE, ".."))
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)


def _p(path):
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(HERE, path))


@dataclass
class StreamUtterance(Utterance):
    text: str = ""
    proc_s: float = 0.0
    provider_metadata: dict = field(default_factory=dict)


class RecoveryAudioBuffer:
    def __init__(self, max_samples):
        self.max_samples = max(512, int(max_samples))
        self.frames = deque()
        self.samples = 0
        self.dropped_samples = 0
        self.replayed_overlap_samples = 0

    def append(self, frame):
        saved = np.asarray(frame, dtype=np.float32).copy()
        self.frames.append(saved)
        self.samples += len(saved)
        while self.samples > self.max_samples and self.frames:
            removed = self.frames.popleft()
            self.samples -= len(removed)
            self.dropped_samples += len(removed)

    def discard_before(self, end_sample, total_samples):
        start_sample = max(0, int(total_samples) - self.samples)
        frame_aligned_end = int(end_sample) - int(end_sample) % 512
        discard = max(0, min(self.samples, frame_aligned_end - start_sample))
        remaining = discard
        while remaining and self.frames:
            frame = self.frames[0]
            if len(frame) <= remaining:
                self.frames.popleft()
                self.samples -= len(frame)
                remaining -= len(frame)
            else:
                self.frames[0] = frame[remaining:].copy()
                self.samples -= remaining
                remaining = 0
        retained_start = start_sample + discard
        self.replayed_overlap_samples += max(
            0, min(int(end_sample), int(total_samples)) - retained_start,
        )
        return discard

    def take(self, total_samples):
        frames = list(self.frames)
        start_sample = max(0, total_samples - self.samples)
        dropped_seconds = self.dropped_samples / SR
        self.clear()
        return frames, start_sample, dropped_seconds

    def clear(self):
        self.frames.clear()
        self.samples = 0
        self.dropped_samples = 0
        self.replayed_overlap_samples = 0


class StreamingASR:
    def __init__(self, cfg, on_partial=None):
        a = cfg["asr"]
        c = a.get("zipformer") or {}
        self.on_partial = on_partial
        self.max_utt_s = cfg["vad"].get("max_utterance_ms", 8000) / 1000.0 * 2.5
        self.min_speech_s = cfg["vad"].get("min_speech_ms", 250) / 1000.0
        c2 = c.get("merge", {})
        self.merge_below_s = c2.get("below_seconds", 2.0)
        self.merge_below_chars = c2.get("below_chars", 8)
        self.carry_max_s = c2.get("carry_max_seconds", 6.0)
        self._carry_text = ""
        self._carry_audio = []
        self._carry_start = None

        import sherpa_onnx
        d = _p(c.get("model_dir",
                     "models/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20"))
        sfx = ".int8.onnx" if c.get("int8", True) else ".onnx"
        t0 = time.time()
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=os.path.join(d, "tokens.txt"),
            encoder=os.path.join(d, "encoder-epoch-99-avg-1" + sfx),
            decoder=os.path.join(d, "decoder-epoch-99-avg-1.onnx"),
            joiner=os.path.join(d, "joiner-epoch-99-avg-1" + sfx),
            num_threads=a.get("cpu_threads", 6),
            sample_rate=SR, feature_dim=80, decoding_method="greedy_search",
            enable_endpoint_detection=True,
            rule1_min_trailing_silence=c.get("rule1_min_trailing_silence", 2.4),
            rule2_min_trailing_silence=c.get("rule2_min_trailing_silence", 0.8),
            rule3_min_utterance_length=c.get("rule3_min_utterance_length", 300),
        )
        from asr_backends import make_punct
        self.punct = make_punct(a)
        self.load_s = time.time() - t0

        self.stream = self.rec.create_stream()
        self.buf = []              # audio of the current sentence (needed for speaker identification)
        self.samples = 0           # total samples fed in = the time axis
        self.seg_start = 0.0
        self.last_end = None        # position of the last sentence break
        self.last_gap_end = None    # end time of the previous sentence that was **actually finalized**, used to compute the paragraph gap
        self.partial = ""
        self.proc_s = 0.0          # cumulative decode time of the current sentence
        self.speaking = False
        self.speech_prob = 0.0     # the bar drawn in the UI; streaming has no VAD probability, so approximate with whether text is coming out
        self.total_proc = 0.0      # cumulative decode time, used to compute RTF

    @property
    def rtf(self):
        t = self.samples / SR
        return (self.total_proc / t) if t > 0.5 else 0.0

    @property
    def backlog(self):
        return 0

    def push(self, frame):
        t0 = time.time()
        self.buf.append(frame)
        self.samples += len(frame)
        self.stream.accept_waveform(SR, frame)
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        txt = self.rec.get_result(self.stream)
        if txt and txt != self.partial:
            self.partial = txt
            self.speaking = True
            self.speech_prob = 0.8
            if self.on_partial:
                self.on_partial(txt)
        elif not txt:
            self.speaking = False
            self.speech_prob = 0.0

        dur = (self.samples / SR) - self.seg_start
        is_endpoint = self.rec.is_endpoint(self.stream)
        force = dur >= self.max_utt_s

        if is_endpoint or force:
            utt = self._finish(forced=force)
            self.stream = self.rec.create_stream()
            self.total_proc += time.time() - t0
            return utt

        self.total_proc += time.time() - t0
        return None

    def flush(self):
        u = self._finish(forced=True, final=True) if self.partial.strip() else None
        if u is not None or not self._carry_text:
            return u
        txt, audio, start = self._carry_text, np.concatenate(self._carry_audio), self._carry_start
        self._clear_carry()
        if self.punct:
            txt = self.punct(txt)
        return StreamUtterance(audio=audio, start=start, end=self.samples / SR,
                               gap_before=0.0, forced=True, text=txt)

    def _finish(self, forced=False, final=False):
        txt = self.partial.strip()
        end = self.samples / SR
        audio = np.concatenate(self.buf) if self.buf else np.zeros(0, dtype=np.float32)
        start, proc = self.seg_start, self.proc_s

        self.rec.reset(self.stream)
        self._reset(end)
        self.last_end = end

        if not txt or (end - start) < self.min_speech_s:
            return None

        if self._carry_text:
            txt = self._carry_text + txt
            audio = np.concatenate([np.concatenate(self._carry_audio), audio])
            start = self._carry_start
            self._clear_carry()

        short = (end - start) < self.merge_below_s and len(txt) < self.merge_below_chars
        if short and not final:
            if (end - start) < self.carry_max_s:
                self._carry_text = txt
                self._carry_audio = [audio]
                self._carry_start = start
                return None

        gap = 0.0 if self.last_gap_end is None else max(0.0, start - self.last_gap_end)
        self.last_gap_end = end
        if self.punct:
            txt = self.punct(txt)
        return StreamUtterance(audio=audio, start=start, end=end, gap_before=gap,
                               forced=forced, text=txt, proc_s=proc)

    def _clear_carry(self):
        self._carry_text = ""
        self._carry_audio = []
        self._carry_start = None

    def _reset(self, now):
        self.buf = []
        self.seg_start = now
        self.partial = ""
        self.proc_s = 0.0
        self.speaking = False
        self.speech_prob = 0.0


class ProviderStreamingASR:
    """Universal streaming adapter wrapping any ASR provider from backend/asr/providers/."""

    def __init__(self, cfg, on_partial=None, provider_name=None, language=None):
        import asr
        self.cfg = cfg
        self.on_partial = on_partial
        pname = provider_name or cfg.get("asr", {}).get("backend", "indicconformer")
        self.provider = asr.get_provider(pname, cfg)
        self.session_id = f"sess_{int(time.time()*1000)}"
        self.language = language or cfg.get("asr", {}).get("language", "en-IN")
        self.provider.stream_start(self.session_id, self.language)
        asr_config = cfg.get("asr", {})
        recovery_seconds = max(1, min(30, int(asr_config.get("auto_recovery_buffer_seconds", 12))))
        self.recovery_audio = RecoveryAudioBuffer(recovery_seconds * SR)
        self.samples = 0
        self.buf = []
        self.buf_start_sample = 0
        self.seg_start = 0.0
        self.provider_time_offset = 0.0
        self.last_end = 0.0
        self.total_proc = 0.0
        self.provider_audio_submitted_bytes = 0
        self.provider_audio_sent_bytes = 0
        self.provider_final_state = ""
        self.provider_final_error = ""
        self.provider_diagnostics = {}
        self.pipeline_counts = {
            "provider_events_consumed": 0,
            "parsed_transcript_events": 0,
            "interim_events_consumed": 0,
            "final_events_consumed": 0,
            "nonempty_final_events_consumed": 0,
            "empty_final_events_consumed": 0,
            "stream_utterances_created": 0,
            "empty_final_caption_candidates": 0,
        }
        self.load_s = 0.05
        self.speaking = False
        self.speech_prob = 0.0
        self._provider_error_reported = False

    @property
    def rtf(self):
        t = self.samples / SR
        return (self.total_proc / t) if t > 0.5 else 0.0

    @property
    def backlog(self):
        return 0

    def push(self, frame):
        t0 = time.time()
        self.buf.append(frame)
        self.samples += len(frame)
        if self.provider.name == "deepgram":
            self.recovery_audio.append(frame)
        pcm_bytes = (frame * 32767.0).astype("<i2").tobytes()
        partials, finals = self.provider.feed_pcm16k(self.session_id, pcm_bytes)
        provider_metadata = {}
        events = []
        if self.provider.name == "deepgram":
            events = self.provider.take_last_events(self.session_id)
            self._record_provider_events(events)
            provider_metadata = self._result_metadata(events)
        stream_error = ""
        if self.provider.name == "deepgram":
            stream_error = self.provider.status(self.session_id)["error"]

        if partials and self.on_partial:
            self.on_partial(partials[-1])
            self.speaking = True
            self.speech_prob = 0.8
        else:
            self.speech_prob = 0.0

        self.total_proc += time.time() - t0

        if finals:
            text = " ".join(finals).strip()
            utterance = self._make_final_utterance(
                text, events, provider_metadata, proc_s=time.time() - t0,
            )
            if utterance is not None:
                return utterance
        if stream_error and not self._provider_error_reported:
            self._provider_error_reported = True
            raise RuntimeError(stream_error)
        return None

    def take_recovery_frames(self):
        if self.provider.name != "deepgram":
            return [], self.samples, 0.0
        return self.recovery_audio.take(self.samples)

    def _result_metadata(self, events):
        metadata = self.provider.result_metadata(events)
        if self.provider_time_offset:
            for word in metadata.get("asr_words", []):
                for key in ("start", "end"):
                    if isinstance(word.get(key), (int, float)):
                        word[key] = round(word[key] + self.provider_time_offset, 3)
        return metadata

    def _record_provider_events(self, events):
        self.pipeline_counts["provider_events_consumed"] += len(events)
        for event in events:
            if event.get("type") != "Results":
                continue
            alternatives = event.get("channel", {}).get("alternatives") or []
            transcript = alternatives[0].get("transcript") if alternatives else None
            if isinstance(transcript, str):
                self.pipeline_counts["parsed_transcript_events"] += 1
            if not event.get("is_final"):
                self.pipeline_counts["interim_events_consumed"] += 1
                continue
            self.pipeline_counts["final_events_consumed"] += 1
            if isinstance(transcript, str) and transcript.strip():
                self.pipeline_counts["nonempty_final_events_consumed"] += 1
            else:
                self.pipeline_counts["empty_final_events_consumed"] += 1

    def _final_end_sample(self, events):
        ends = []
        for event in events:
            if event.get("type") != "Results" or not event.get("is_final"):
                continue
            alternatives = event.get("channel", {}).get("alternatives") or []
            text = alternatives[0].get("transcript", "") if alternatives else ""
            start, duration = event.get("start"), event.get("duration")
            if (not isinstance(text, str) or not text.strip()
                    or not isinstance(start, (int, float))
                    or not isinstance(duration, (int, float))
                    or duration < 0):
                continue
            end = self.provider_time_offset + start + duration
            if np.isfinite(end):
                ends.append(round(end * SR))
        start_sample = max(self.buf_start_sample, round(self.seg_start * SR))
        if not ends:
            return self.samples
        end_sample = max(ends)
        if end_sample <= start_sample or end_sample > self.samples:
            return self.samples
        return max(start_sample, end_sample)

    def _make_final_utterance(self, text, events, provider_metadata, forced=False, proc_s=0.0):
        text = (text or "").strip()
        if not text:
            self.pipeline_counts["empty_final_caption_candidates"] += 1
            return None
        end_sample = self._final_end_sample(events)
        end = max(self.seg_start, end_sample / SR)
        audio = np.concatenate(self.buf) if self.buf else np.zeros(0, dtype=np.float32)
        prefix_samples = max(0, min(len(audio), end_sample - self.buf_start_sample))
        caption_audio = audio[:prefix_samples]
        remaining_audio = audio[prefix_samples:]
        self.buf = [remaining_audio] if remaining_audio.size else []
        self.buf_start_sample = end_sample
        start = self.seg_start
        self.seg_start = end
        self.last_end = end
        if self.provider.name == "deepgram":
            self.recovery_audio.discard_before(end_sample, self.samples)
        self.pipeline_counts["stream_utterances_created"] += 1
        return StreamUtterance(
            audio=caption_audio, start=start, end=end, gap_before=0.0, text=text,
            forced=forced, proc_s=proc_s, provider_metadata=provider_metadata,
        )

    def diagnostics_snapshot(self):
        provider = {}
        if self.provider.name == "deepgram":
            provider = (self.provider_diagnostics or
                        self.provider.status(self.session_id))
        return {
            "provider": dict(provider),
            "stream": dict(self.pipeline_counts),
            "recovery_audio": {
                "buffered_samples": self.recovery_audio.samples,
                "overflow_dropped_samples": self.recovery_audio.dropped_samples,
                "frame_alignment_overlap_samples": self.recovery_audio.replayed_overlap_samples,
            },
        }

    def flush(self):
        if self.provider.name == "deepgram":
            self.provider.finish(self.session_id)
        finals = self.provider.finals(self.session_id)
        provider_metadata = {}
        events = []
        if self.provider.name == "deepgram":
            events = self.provider.take_last_events(self.session_id)
            self._record_provider_events(events)
            provider_metadata = self._result_metadata(events)
            connection = self.provider.sessions.get(self.session_id)
            if connection is not None:
                self.provider_audio_submitted_bytes = connection.submitted
                self.provider_audio_sent_bytes = connection.sent
            status = self.provider.status(self.session_id)
            self.provider_final_state = status["state"]
            self.provider_final_error = status["error"]
            self.provider_diagnostics = dict(status)
        utterance = None
        self.provider.close(self.session_id)
        if finals:
            utterance = self._make_final_utterance(
                " ".join(finals), events, provider_metadata, forced=True,
            )
        return utterance

    def drain_pending_finals(self):
        if self.provider.name != "deepgram":
            return None
        finals = self.provider.finals(self.session_id)
        events = self.provider.take_last_events(self.session_id)
        self._record_provider_events(events)
        provider_metadata = self._result_metadata(events)
        utterance = self._make_final_utterance(
            " ".join(finals), events, provider_metadata,
        ) if finals else None
        status = self.provider.status(self.session_id)
        self.provider_final_state = status["state"]
        self.provider_final_error = status["error"]
        self.provider_diagnostics = dict(status)
        return utterance
