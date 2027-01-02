"""Compare local streaming VAD profiles against manually annotated 16 kHz speech intervals."""

import argparse
import json
import math
from pathlib import Path
import sys
import time

import numpy as np
import soundfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.service.vad import FRAME, SR, Segmenter, StreamVAD

METRIC_FRAME_SAMPLES = SR // 100
PROFILES = {
    "current": {
        "threshold": 0.35, "exit_threshold": 0.22, "min_speech_ms": 180,
        "min_silence_ms": 360, "max_utterance_ms": 5500, "pad_ms": 160,
    },
    "quiet": {
        "threshold": 0.28, "exit_threshold": 0.18, "min_speech_ms": 120,
        "min_silence_ms": 360, "max_utterance_ms": 5500, "pad_ms": 200,
    },
    "noise_rejection": {
        "threshold": 0.42, "exit_threshold": 0.28, "min_speech_ms": 250,
        "min_silence_ms": 420, "max_utterance_ms": 5500, "pad_ms": 160,
    },
    "short_pauses": {
        "threshold": 0.35, "exit_threshold": 0.22, "min_speech_ms": 180,
        "min_silence_ms": 220, "max_utterance_ms": 5500, "pad_ms": 160,
    },
    "long_pauses": {
        "threshold": 0.35, "exit_threshold": 0.22, "min_speech_ms": 180,
        "min_silence_ms": 600, "max_utterance_ms": 5500, "pad_ms": 160,
    },
    "short_padding": {
        "threshold": 0.35, "exit_threshold": 0.22, "min_speech_ms": 180,
        "min_silence_ms": 360, "max_utterance_ms": 5500, "pad_ms": 80,
    },
    "long_padding": {
        "threshold": 0.35, "exit_threshold": 0.22, "min_speech_ms": 180,
        "min_silence_ms": 360, "max_utterance_ms": 5500, "pad_ms": 240,
    },
}


def _interval_frames(intervals, frame_count):
    mask = np.zeros(frame_count, dtype=bool)
    for start, end in intervals:
        first = max(0, int(math.floor(start * 100)))
        last = min(frame_count, int(math.ceil(end * 100)))
        if first < last:
            mask[first:last] = True
    return mask


def score_intervals(reference, predicted, duration_seconds):
    """Score speech-region coverage and clipping at 10 ms resolution."""
    frame_count = int(math.ceil(duration_seconds * 100))
    reference_mask = _interval_frames(reference, frame_count)
    predicted_mask = _interval_frames(predicted, frame_count)
    tp = int(np.count_nonzero(reference_mask & predicted_mask))
    fp = int(np.count_nonzero(~reference_mask & predicted_mask))
    fn = int(np.count_nonzero(reference_mask & ~predicted_mask))
    non_speech_frames = frame_count - int(np.count_nonzero(reference_mask))
    speech_frames = int(np.count_nonzero(reference_mask))
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None

    boundary_clips = []
    for start, end in reference:
        first = max(0, int(math.floor(start * 100)))
        last = min(frame_count, int(math.ceil(end * 100)))
        detected = np.flatnonzero(predicted_mask[first:last])
        if not detected.size:
            onset_ms = end_ms = max(0, last - first) * 10
        else:
            onset_ms = int(detected[0]) * 10
            end_ms = (last - first - int(detected[-1]) - 1) * 10
        boundary_clips.append((onset_ms, end_ms))

    return {
        "speech_precision": precision,
        "speech_recall": recall,
        "false_speech_seconds_per_non_speech_minute": (
            fp / 100 / (non_speech_frames / 100) * 60 if non_speech_frames else None
        ),
        "speech_uncovered_ms": fn * 10,
        "onset_clipped_ms": [item[0] for item in boundary_clips],
        "end_clipped_ms": [item[1] for item in boundary_clips],
        "speech_labeled_ms": speech_frames * 10,
        "false_positive_ms": fp * 10,
    }


def read_annotations(path, duration_seconds):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("sample_rate_hz") != SR:
        raise ValueError(f"Annotations must declare sample_rate_hz={SR}")
    intervals = data.get("speech_intervals")
    if not isinstance(intervals, list):
        raise ValueError("Annotations must contain a speech_intervals list")
    result = []
    for item in intervals:
        if not isinstance(item, dict):
            raise ValueError("Each speech interval must be an object")
        start, end = item.get("start_s"), item.get("end_s")
        if (not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not math.isfinite(start) or not math.isfinite(end)
                or start < 0 or end <= start or end > duration_seconds + 0.02):
            raise ValueError("Speech intervals must be finite, ordered and inside the audio duration")
        result.append((float(start), float(end)))
    return result


def evaluate_profile(audio, annotations, profile, vad):
    vad.reset()
    segmenter = Segmenter({"vad": profile}, vad=vad)
    intervals = []
    onset_detections = []
    forced_splits = 0
    started = time.perf_counter()
    for offset in range(0, len(audio), FRAME):
        frame = audio[offset:offset + FRAME]
        if len(frame) < FRAME:
            frame = np.pad(frame, (0, FRAME - len(frame)))
        was_speaking = segmenter.speaking
        utterance = segmenter.push(frame)
        if not was_speaking and segmenter.speaking:
            onset_detections.append(segmenter.pos / SR)
        if utterance is not None:
            intervals.append((max(0.0, utterance.start), min(len(audio) / SR, utterance.end)))
            forced_splits += int(utterance.forced)
    utterance = segmenter.flush()
    if utterance is not None:
        intervals.append((max(0.0, utterance.start), min(len(audio) / SR, utterance.end)))
    elapsed = time.perf_counter() - started

    onset_errors = []
    unmatched = set(range(len(onset_detections)))
    for start, _ in annotations:
        if not unmatched:
            break
        match = min(unmatched, key=lambda index: abs(onset_detections[index] - start))
        if abs(onset_detections[match] - start) <= 2.0:
            onset_errors.append(round((onset_detections[match] - start) * 1000, 1))
            unmatched.remove(match)
    metrics = score_intervals(annotations, intervals, len(audio) / SR)
    metrics.update({
        "utterance_count": len(intervals),
        "unmatched_detected_utterances": sum(not any(min(end, ref_end) > max(start, ref_start)
                                                  for ref_start, ref_end in annotations)
                                             for start, end in intervals),
        "missed_reference_intervals": sum(not any(min(end, ref_end) > max(start, ref_start)
                                                 for start, end in intervals)
                                            for ref_start, ref_end in annotations),
        "forced_split_count": forced_splits,
        "rejected_audio_ms": round(segmenter.rejected_samples / SR * 1000, 1),
        "onset_detection_latency_ms": onset_errors,
        "mean_onset_detection_latency_ms": (
            round(sum(onset_errors) / len(onset_errors), 1) if onset_errors else None
        ),
        "realtime_factor": round(elapsed / (len(audio) / SR), 4),
    })
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path)
    parser.add_argument("annotations", type=Path, help="UTF-8 JSON with 16 kHz speech_intervals")
    parser.add_argument("--profiles", nargs="+", choices=tuple(PROFILES), default=list(PROFILES))
    parser.add_argument("--model", type=Path, help="Optional local Silero ONNX path")
    args = parser.parse_args()

    audio, sample_rate = soundfile.read(args.wav, dtype="float32")
    if sample_rate != SR or audio.ndim != 1 or not len(audio):
        parser.error("Expected non-empty mono 16 kHz WAV audio")
    try:
        annotations = read_annotations(args.annotations, len(audio) / SR)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))

    vad = StreamVAD(str(args.model) if args.model else None)
    results = {}
    for name in args.profiles:
        profile = dict(PROFILES[name])
        results[name] = {
            "config": profile,
            "metrics": evaluate_profile(audio, annotations, profile, vad),
        }
    print(json.dumps({
        "audio_name": args.wav.name,
        "sample_rate_hz": SR,
        "duration_seconds": round(len(audio) / SR, 3),
        "annotation_intervals": len(annotations),
        "metric_resolution_ms": 10,
        "profiles": results,
    }, indent=2))


if __name__ == "__main__":
    main()
