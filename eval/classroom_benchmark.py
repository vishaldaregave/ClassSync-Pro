"""Validate and replay consented classroom benchmarks. This CLI cannot send cloud audio."""

import argparse
import asyncio
from decimal import Decimal, InvalidOperation
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import re
import sys
import tempfile
from types import SimpleNamespace

import numpy as np
import soundfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.bench_local import normalize
from eval.bench_vad import PROFILES, StreamVAD, evaluate_profile
from eval.classroom_metrics import (caption_metrics, correction_review_metrics, diarization,
                                    match_boundaries, switch_events, voiceprint_trials)
from eval.replay_captions import MAX_CLOUD_SECONDS, replay

RATE = 16000
LANGUAGES = {"en", "hi", "mr", "mixed"}
SCENARIOS = {"indian_english", "hindi_english", "marathi_english", "multiple_speakers",
             "classroom_noise", "interruptions", "overlapping_speech", "long_pauses",
             "continuous_session", "read_speech_control", "synthetic_control"}
SOURCES = {"classroom", "licensed_read_speech", "synthetic_control"}
PSEUDONYM = re.compile(r"[a-zA-Z0-9_-]{1,64}\Z")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def bound_rows(rows, duration, label, *, nonoverlap=False):
    if not isinstance(rows, list):
        raise ValueError(f"{label} must be a list of intervals")
    previous_start = previous_end = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{label} must contain interval objects")
        start, end = row.get("start_s"), row.get("end_s")
        if (type(start) not in (int, float) or type(end) not in (int, float)
                or not math.isfinite(start) or not math.isfinite(end)
                or not 0 <= start < end <= duration or start < previous_start
                or (nonoverlap and start < previous_end)):
            raise ValueError(f"Invalid, overlapping or out-of-order interval in {label}")
        previous_start, previous_end = start, end
    return rows


def load_manifest(path):
    path = path.resolve()
    data = read_json(path)
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("Expected a version 1 recording manifest")
    recording = data.get("recording_id")
    if not isinstance(recording, str) or not PSEUDONYM.fullmatch(recording):
        raise ValueError("recording_id must be a pseudonymous identifier")
    if path.is_relative_to(ROOT):
        raise ValueError("Keep benchmark inputs outside the Git checkout")
    kind = data.get("source_kind")
    if kind not in SOURCES:
        raise ValueError("source_kind must distinguish classroom, licensed read speech, and synthetic controls")
    provenance = data.get("provenance")
    if not isinstance(provenance, dict) or provenance.get("local_use_documented") is not True:
        raise ValueError("Local use must be documented before benchmarking")
    if kind == "classroom" and (provenance.get("all_audible_participants_consented") is not True
                                or provenance.get("reference_reviewed") is not True):
        raise ValueError("Classroom audio requires documented consent and a reviewed reference")
    if not isinstance(provenance.get("basis"), str) or not provenance["basis"].strip():
        raise ValueError("Record the consent or license basis without including personal details")
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios or any(
            not isinstance(item, str) or item not in SCENARIOS for item in scenarios):
        raise ValueError("Supply the applicable scenarios")
    if kind != "classroom" and not set(scenarios) <= {"read_speech_control", "synthetic_control"}:
        raise ValueError("Control audio cannot be labeled as classroom evidence")
    if data.get("recognition_language") not in {"en-IN", "hi", "mr", "mixed"}:
        raise ValueError("Use a canonical recognition_language")
    wav_name = Path(data["wav"])
    wav = (path.parent / wav_name).resolve()
    if wav_name.is_absolute() or not wav.is_relative_to(path.parent):
        raise ValueError("wav must be a relative path inside the private dataset directory")
    info = soundfile.info(wav)
    if (info.format != "WAV" or info.subtype != "PCM_16" or info.channels != 1 or info.samplerate != RATE
            or info.frames < 1600):
        raise ValueError("Expected mono 16 kHz PCM16 WAV of at least 100 ms")
    if sha256(wav) != data.get("audio_sha256"):
        raise ValueError("Audio SHA-256 differs from the reviewed manifest")
    duration = info.frames / RATE
    segments = bound_rows(data.get("segments"), duration, "segments", nonoverlap=True)
    identifiers = set()
    for segment in segments:
        identifier, text = segment.get("id"), segment.get("text")
        if (type(identifier) is not int or identifier in identifiers or segment.get("language") not in LANGUAGES
                or not isinstance(text, str) or not normalize(text) or len(text) > 1000):
            raise ValueError("Reference segments need unique integer IDs and labeled verbatim text of 1-1000 characters")
        identifiers.add(identifier)
        for field in ("terms", "critical_spans", "highlights"):
            strings = segment.get(field, [])
            if not isinstance(strings, list) or any(not isinstance(item, str) or not item.strip() or item not in text
                                                    for item in strings):
                raise ValueError(f"{field} must be a list of exact quotations from its segment")
        spans = bound_rows(segment.get("language_spans", []), duration, "language_spans", nonoverlap=True)
        for span in spans:
            if (not segment["start_s"] <= span["start_s"] < span["end_s"] <= segment["end_s"]
                    or span.get("language") not in LANGUAGES - {"mixed"}
                    or not isinstance(span.get("text"), str) or not normalize(span["text"])
                    or span["text"] not in text):
                raise ValueError("Language spans must be timed verbatim excerpts inside the parent segment")
    speech = bound_rows(data.get("speech_intervals"), duration, "speech_intervals", nonoverlap=True)
    turns = bound_rows(data.get("speaker_turns", []), duration, "speaker_turns")
    for turn in turns:
        if not isinstance(turn.get("speaker"), str) or not PSEUDONYM.fullmatch(turn["speaker"]):
            raise ValueError("Speaker labels must be pseudonyms")
    voice_trials = bound_rows(data.get("voiceprint_trials", []), duration, "voiceprint_trials", nonoverlap=True)
    if any(not isinstance(trial.get("speaker"), str) or not PSEUDONYM.fullmatch(trial["speaker"])
           for trial in voice_trials):
        raise ValueError("Voiceprint trials need pseudonymous expected identities or 'unknown'")
    sentence_ends = data.get("sentence_boundaries_s")
    if sentence_ends is not None and (not isinstance(sentence_ends, list) or
            any(type(value) not in (int, float) or not 0 <= value <= duration for value in sentence_ends) or
            sentence_ends != sorted(set(sentence_ends))):
        raise ValueError("Sentence boundaries must be unique ordered elapsed times within the recording")
    if not segments and not speech and "classroom_noise" not in scenarios:
        raise ValueError("A recording needs a reference transcript or speech boundaries")
    return data, wav, info


def fresh_output(directory):
    directory = directory.resolve()
    if directory.is_relative_to(ROOT):
        raise ValueError("Reports must be stored outside the Git checkout")
    directory.mkdir(exist_ok=False, parents=True)
    return directory


def write_report(path, data):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


def metadata(manifest, info):
    versions = {name: importlib.metadata.version(name) for name in
                ("faster-whisper", "ctranslate2", "onnxruntime", "numpy", "psutil", "soundfile")}
    return {"recording_id": manifest["recording_id"], "source_kind": manifest["source_kind"],
            "scenarios": manifest["scenarios"], "audio_sha256": manifest["audio_sha256"],
            "recognition_language": manifest["recognition_language"], "duration_s": info.frames / RATE,
            "samples": info.frames, "host": platform.platform(), "python": platform.python_version(),
            "packages": versions}


def cloud_plan(args, manifest, info):
    sent_samples = info.frames + RATE
    try:
        rate = Decimal(args.usd_per_minute)
        if not rate.is_finite() or rate <= 0:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError("Supply a current positive Nova-3 price in USD/minute") from None
    seconds = Decimal(sent_samples) / RATE
    return {"provider": "Deepgram Nova-3", "passes": 1, "automatic_retries": 0,
            "tail_s": 1, "audio_sha256": manifest["audio_sha256"],
            "recognition_language": manifest["recognition_language"], "endpoint": args.endpoint,
            "price_source": args.price_source, "usd_per_minute": str(rate),
            "exact_sent_samples": sent_samples, "exact_sent_seconds": str(seconds),
            "estimated_usd_before_tax_or_billing_rounding": str(round(seconds / 60 * rate, 8)),
            "fits_existing_replay_cap": sent_samples <= MAX_CLOUD_SECONDS * RATE,
            "third_party_consent_documented": manifest["provenance"].get("third_party_consent_documented") is True,
            "operator_approval_required": True, "requests_made": 0}


def score_caption_recording(manifest, timeline):
    scores = caption_metrics(manifest["segments"], timeline, RATE)
    spans = [dict(span, id=index) for index, span in enumerate(
        (span for segment in manifest["segments"] for span in segment.get("language_spans", [])), 1)]
    if spans:
        scores["language_span_alignment"] = caption_metrics(spans, timeline, RATE)["per_language"]
    if "sentence_boundaries_s" in manifest:
        scores["sentence_boundaries"] = match_boundaries(manifest["sentence_boundaries_s"],
                                                          [row["end"] for row in timeline["finals"]], .3)
    return scores


def run_local(args, manifest, wav, info, out):
    model = args.model.resolve()
    if not (model / "model.bin").is_file() or not (model / "config.json").is_file():
        raise ValueError("Use an already installed Faster-Whisper model directory with model.bin and config.json")
    pcm, _ = soundfile.read(wav, dtype="int16")
    glossary = None
    if args.glossary:
        glossary = [term.strip() for term in args.glossary.read_text(encoding="utf-8-sig").splitlines() if term.strip()]
        if len(glossary) > 32 or any(len(term) > 60 for term in glossary) or len(", ".join(glossary)) > 768:
            raise ValueError("Glossary exceeds the benchmark hotword budget")
    if args.speaker_clustering and (manifest["provenance"].get("voiceprint_consent_documented") is not True
                                    or not manifest.get("speaker_turns")):
        raise ValueError("Local speaker clustering requires separate documented consent and reference turns")
    translation_source = {"en-IN": "en", "hi": "hi", "mr": "mr", "mixed": "auto"}[manifest["recognition_language"]]
    if args.translate_to:
        if args.translate_to == translation_source:
            raise ValueError("The translation target must differ from the source")
        from eval.study_quality import api
        if not any(row["name"] == "qwen2.5:3b" for row in api(11434, "tags")["models"]):
            raise ValueError("The loopback Qwen 2.5 3B model must already be installed")
    options = SimpleNamespace(
        backend="whisper", model=str(model), device=args.device, cuda_compute_type="int8_float16",
        preview_mode=args.preview, beam_size=2, repeats=1, gap=1,
        source=translation_source if args.translate_to else "en", translation_target=args.translate_to,
        speaker_opt_in=args.speaker_clustering,
        recognition_language=manifest["recognition_language"], terms=None, reference=None,
        glossary=glossary, require_cuda=args.device == "cuda", ollama_probe=False,
        vad_threshold=None, vad_exit_threshold=None, vad_min_speech_ms=None, vad_min_silence_ms=None,
        vad_max_utterance_ms=None, timeline=True, bounded_scoring=True,
    )
    with tempfile.TemporaryDirectory(prefix="classroom-replay-", dir=out, ignore_cleanup_errors=True) as scratch:
        result = asyncio.run(replay(options, pcm, scratch))
    if result["active_provider"] != "whisper":
        raise ValueError("Replay did not stay on Faster-Whisper")
    timeline = result.pop("timeline")
    scores = score_caption_recording(manifest, timeline)
    if args.speaker_clustering:
        if not result["speaker_clustering_enabled"]:
            raise ValueError("Local speaker clustering was requested but could not start")
        duration = info.frames / RATE
        turns = [{"start_s": max(0, item["start"]), "end_s": min(duration, item["end"]),
                  "speaker": str(item["speaker_id"]) if item.get("speaker_conf", 0) > 0 else "unknown"}
                 for item in timeline["finals"] if min(duration, item["end"]) > max(0, item["start"])]
        reference = manifest["speaker_turns"]
        scores["caption_speaker_clustering"] = diarization(reference, turns, duration_s=duration)
        scores["caption_speaker_switches"] = switch_events(reference, turns)
    write_report(out / "whisper.json", {**metadata(manifest, info), "mode": "local",
                 "model": model.name, "model_sha256": sha256(model / "model.bin"),
                 "glossary_digest": sha256(args.glossary) if args.glossary else None,
                 "provider": result, "scores": scores})
    write_report(out / "whisper-private-timeline.json", {"audio_sha256": manifest["audio_sha256"],
                 "provider": "whisper", "timeline": timeline})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "local", "vad", "plan-deepgram", "score-speakers", "score-asr", "score-corrections"):
        command = commands.add_parser(name)
        command.add_argument("manifest", type=Path)
        if name != "validate":
            command.add_argument("output", type=Path, help="New private output folder outside the checkout")
        if name == "local":
            command.add_argument("--model", type=Path, required=True, help="Existing local Whisper snapshot")
            command.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
            command.add_argument("--preview", choices=("auto", "on", "off"), default="auto")
            command.add_argument("--glossary", type=Path, help="Optional independently prepared course glossary")
            command.add_argument("--translate-to", choices=("en", "hi", "mr"),
                                 help="Measure the existing loopback subtitle workload")
            command.add_argument("--speaker-clustering", action="store_true",
                                 help="Requires separate documented voiceprint consent and reference turns")
        if name == "vad":
            command.add_argument("--profiles", nargs="+", choices=tuple(PROFILES),
                                 default=["current", "noise_rejection", "long_pauses"])
        if name == "plan-deepgram":
            command.add_argument("--usd-per-minute", required=True)
            command.add_argument("--price-source", required=True, help="Pricing reference including checked date")
            command.add_argument("--endpoint", choices=("india", "us", "eu"), required=True)
        if name in ("score-speakers", "score-asr", "score-corrections"):
            command.add_argument("predictions", type=Path, help="Private, hash-bound JSON from a completed run")
    args = parser.parse_args()
    try:
        manifest, wav, info = load_manifest(args.manifest)
        report = metadata(manifest, info)
        if args.command == "validate":
            print(json.dumps({**report, "reference_segments": len(manifest["segments"])}))
            return
        out = fresh_output(args.output)
        if args.command == "local":
            run_local(args, manifest, wav, info, out)
        elif args.command == "vad":
            vad = StreamVAD()
            audio, _ = soundfile.read(wav, dtype="float32")
            reference = [(turn["start_s"], turn["end_s"]) for turn in manifest["speech_intervals"]]
            results = {name: {"profile": PROFILES[name], "metrics": evaluate_profile(audio, reference, PROFILES[name], vad)}
                       for name in args.profiles}
            write_report(out / "vad.json", {**report, "profiles": results})
        elif args.command == "plan-deepgram":
            write_report(out / "deepgram-plan.json", {**report, **cloud_plan(args, manifest, info)})
        else:
            predictions = read_json(args.predictions)
            if predictions.get("audio_sha256") != manifest["audio_sha256"]:
                raise ValueError("Predictions must identify the same audio by SHA-256")
            if args.command == "score-corrections":
                queue = predictions["scores"]["correction_review_queue"]
                write_report(out / "corrections.json", {**report, **correction_review_metrics(queue)})
            elif args.command == "score-asr":
                if predictions.get("provider") not in {"whisper", "deepgram", "mock"}:
                    raise ValueError("Declare the provider supplying the trace")
                write_report(out / f"{predictions['provider']}-scores.json", {
                    **report, "provider": predictions["provider"],
                    "scores": score_caption_recording(manifest, predictions["timeline"]),
                })
            else:
                if not manifest.get("speaker_turns"):
                    raise ValueError("Speaker scoring requires reference turns")
                if predictions.get("voiceprints_used") and (
                        manifest["provenance"].get("voiceprint_consent_documented") is not True):
                    raise ValueError("Voiceprint scoring requires separate documented consent")
                observed = bound_rows(predictions.get("speaker_turns"), info.frames / RATE, "predictions")
                if any(not isinstance(turn.get("speaker"), str) or not PSEUDONYM.fullmatch(turn["speaker"])
                       for turn in observed):
                    raise ValueError("Predicted speaker labels must be pseudonyms or 'unknown'")
                expected = manifest["speaker_turns"]
                identity = None
                if predictions.get("voiceprints_used") and manifest.get("voiceprint_trials"):
                    identity = voiceprint_trials(manifest["voiceprint_trials"], observed)
                write_report(out / "speaker-scores.json", {
                    **report, "provider": predictions.get("provider"),
                    "overlap_inclusive": diarization(expected, observed, duration_s=info.frames / RATE),
                    "speaker_switches": switch_events(expected, observed),
                    "voiceprint_trials": identity,
                })
        print(out)
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        parser.exit(2, f"Benchmark rejected: {error}\n")


if __name__ == "__main__":
    main()
