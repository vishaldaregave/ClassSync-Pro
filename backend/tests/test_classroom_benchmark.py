"""Regression tests for Phase 09 scoring and input boundaries."""

import json

import numpy as np
import pytest
import soundfile

from eval.classroom_benchmark import bound_rows, cloud_plan, load_manifest, sha256
from eval.classroom_metrics import caption_metrics, correction_review_metrics, diarization, switch_events
from eval.replay_captions import raw_segments


def test_manifest_binds_reference_to_audio_and_requires_consent(tmp_path):
    wav = tmp_path / "lesson.wav"
    soundfile.write(wav, np.zeros(16000), 16000, subtype="PCM_16")
    path = tmp_path / "sample.json"
    manifest = {
        "schema_version": 1, "recording_id": "sample", "source_kind": "classroom",
        "provenance": {"local_use_documented": True, "basis": "unit-test", "reference_reviewed": True},
        "scenarios": ["hindi_english"], "recognition_language": "mixed",
        "wav": wav.name, "audio_sha256": sha256(wav),
        "segments": [{"id": 1, "start_s": 0, "end_s": 1, "text": "A cache hit.", "language": "en"}],
        "speech_intervals": [{"start_s": 0, "end_s": 1}],
    }
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="documented consent"):
        load_manifest(path)
    manifest["provenance"]["all_audible_participants_consented"] = True
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert load_manifest(path)[2].frames == 16000
    manifest["audio_sha256"] = "0" * 64
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        load_manifest(path)


def test_interval_validation_rejects_overlap_for_linear_reference():
    rows = [{"start_s": 0, "end_s": 1}, {"start_s": .5, "end_s": 1.5}]
    with pytest.raises(ValueError, match="overlapping"):
        bound_rows(rows, 2, "segments", nonoverlap=True)
    assert bound_rows(rows, 2, "speaker turns") == rows


def test_segment_score_uses_packet_clock_and_keeps_operators():
    ref = [{"id": 1, "start_s": 0, "end_s": .064, "text": "Cache stores 5.0 V", "language": "en",
            "terms": ["Cache"], "critical_spans": ["5.0 V"], "highlights": ["Cache"]},
           {"id": 2, "start_s": .064, "end_s": .1, "text": "दूसरा", "language": "hi"}]
    track = {"packet_samples": 512, "sent_packet_ms": [0, 36, 72, 105], "interim_ms": [20],
             "finals": [{"id": 2, "start": 0, "end": .064, "text": "Cache stores 5.0 V", "delivered_ms": 70,
                         "highlight_spans": [{"text": "Cache"}],
                         "source_segments": [{"start": 0, "end": .064, "raw_text": "Cash stores 5.0 V",
                                              "term_corrections": [{"start": 0, "end": 4, "original": "Cash",
                                                                    "replacement": "Cache"}]}]}]}
    assert len(raw_segments(track["finals"] * 2)) == 1
    score = caption_metrics(ref, track, 16000)
    assert score["missing_reference_segments"] == 1
    assert score["segments"][0]["end_to_last_final_ms"] == 34
    assert score["segments"][0]["first_in_window_interim_ms"] == 20
    assert score["segments"][0]["highlight_exact"]["matched"] == 1
    assert score["per_language"]["en"]["raw"]["terms"]["hits"] == 0
    assert score["per_language"]["en"]["corrected"]["critical_spans"]["hits"] == 1
    queue = score["correction_review_queue"]
    assert len(queue) == 1 and correction_review_metrics(queue)["reviewed_precision"] is None
    queue[0]["verdict"] = "correct"
    assert correction_review_metrics(queue)["reviewed_precision"] == 1


def test_diarization_charges_unrecognized_overlap_and_unknown():
    reference = [{"start_s": 0, "end_s": 1, "speaker": "a"},
                 {"start_s": .5, "end_s": 1.5, "speaker": "b"}]
    predicted = [{"start_s": 0, "end_s": 1, "speaker": "x"},
                 {"start_s": 1, "end_s": 1.5, "speaker": "unknown"}]
    score = diarization(reference, predicted, duration_s=2)
    assert (score["missed_speaker_ms"], score["speaker_confusion_ms"], score["unknown_speaker_ms"]) == (500, 500, 500)
    assert score["der"] == .5 and score["overlap_attribution_recall"] == .5
    assert switch_events(reference, predicted)["matched"] == 0


def test_cloud_plan_prices_actual_sent_samples_without_network():
    from types import SimpleNamespace

    args = SimpleNamespace(usd_per_minute="0.006", price_source="unit-test", endpoint="india")
    manifest = {"audio_sha256": "test", "recognition_language": "mixed", "provenance": {}}
    plan = cloud_plan(args, manifest, SimpleNamespace(frames=104640))
    assert plan["exact_sent_seconds"] == "7.54"
    assert plan["estimated_usd_before_tax_or_billing_rounding"] == "0.00075400"
    assert plan["requests_made"] == 0 and not plan["third_party_consent_documented"]
