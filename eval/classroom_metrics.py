"""Scoring for externally annotated classroom replay traces."""

from collections import Counter, defaultdict
import math
import re
import unicodedata

import numpy as np

from eval.replay_captions import raw_segments, score_transcript, stats
from eval.bench_local import normalize


def overlap(left, right):
    return max(0.0, min(left["end_s"], right["end_s"]) - max(left["start_s"], right["start_s"]))


def group_captions(segments, captions):
    """Assign each caption to the greatest positive overlap, preferring earlier ties."""
    groups = [[] for _ in segments]
    outside = []
    first = 0
    for caption in sorted(captions, key=lambda item: item["start"]):
        span = {"start_s": caption["start"], "end_s": caption["end"]}
        while first < len(segments) and segments[first]["end_s"] <= span["start_s"]:
            first += 1
        matches = []
        for index in range(first, len(segments)):
            if segments[index]["start_s"] >= span["end_s"]:
                break
            amount = overlap(segments[index], span)
            if amount > 0:
                matches.append((amount, index))
        if matches:
            _, index = max(matches, key=lambda item: (item[0], -item[1]))
            groups[index].append(caption)
        else:
            outside.append(caption)
    return groups, outside


def count_phrases(text, phrases, *, exact=False):
    if exact:
        text = unicodedata.normalize("NFC", text)
        # Keep all operators, numerals and units. Only standardize Unicode composition.
        return Counter({term: len(re.findall(r"(?<!\w)" + re.escape(unicodedata.normalize("NFC", term))
                                              + r"(?!\w)", text)) for term in set(phrases)})
    normalized = normalize(text)
    return Counter({term: len(re.findall(r"(?<!\S)" + re.escape(normalize(term)) + r"(?!\S)", normalized))
                    for term in set(phrases)})


def occurrence_score(expected, text, *, exact=False):
    found = count_phrases(text, expected, exact=exact)
    hits = sum((found & expected).values())
    return {"expected": sum(expected.values()), "hits": hits,
            "extra": sum((found - expected).values()), "recall": hits / sum(expected.values()) if expected else None}


def sum_occurrences(rows):
    counts = {key: sum(row[key] for row in rows) for key in ("expected", "hits", "extra")}
    return {**counts, "recall": counts["hits"] / counts["expected"] if counts["expected"] else None}


def caption_metrics(segments, timeline, sample_rate):
    finals = timeline["finals"]
    corrected, outside = group_captions(segments, finals)
    raw, _ = group_captions(segments, raw_segments(finals))
    packets = timeline["sent_packet_ms"]
    packet_size = timeline["packet_samples"]
    interims = timeline["interim_ms"]

    def sent_at(seconds, *, end=False):
        sample = math.ceil(seconds * sample_rate) - 1 if end else math.floor(seconds * sample_rate)
        index = sample // packet_size
        return packets[index] if 0 <= index < len(packets) else None

    details = []
    for reference, original, captions in zip(segments, raw, corrected):
        onset = sent_at(reference["start_s"])
        end = sent_at(reference["end_s"], end=True)
        first = captions[0]["delivered_ms"] if captions else None
        last = max((item["delivered_ms"] for item in captions), default=None)
        # Interim text has no reliable per-event audio offset. Restrict it to the annotated window.
        interim_end = min(end, first) if end is not None and first is not None else end
        interim = next((stamp for stamp in interims if onset <= stamp <= interim_end), None) if (
            onset is not None and interim_end is not None) else None
        row = {"id": reference["id"], "language": reference["language"], "final_count": len(captions),
               "raw": " ".join(item["text"] for item in original),
               "corrected": " ".join(item["text"] for item in captions),
               "first_in_window_interim_ms": interim - onset if interim is not None else None,
               "onset_to_first_final_ms": first - onset if first is not None and onset is not None else None,
               "end_to_last_final_ms": last - end if last is not None and end is not None else None,
               "start_offset_ms": (min(item["start"] for item in captions) - reference["start_s"]) * 1000
               if captions else None,
               "end_offset_ms": (max(item["end"] for item in captions) - reference["end_s"]) * 1000
               if captions else None}
        for track in ("raw", "corrected"):
            row[f"{track}_terms"] = occurrence_score(Counter(reference.get("terms", [])), row[track])
            row[f"{track}_critical_spans"] = occurrence_score(Counter(reference.get("critical_spans", [])),
                                                              row[track], exact=True)
        if "highlights" in reference:
            expected = set(map(normalize, reference["highlights"]))
            predicted = {normalize(span["text"]) for item in captions for span in item.get("highlight_spans", [])}
            row["highlight_exact"] = {"matched": len(expected & predicted), "expected": len(expected),
                                      "predicted": len(predicted)}
        details.append(row)

    by_language = defaultdict(list)
    for reference, row in zip(segments, details):
        by_language[reference["language"]].append((reference, row))
    by_language_metrics = {}
    for language, rows in by_language.items():
        # Sum local edit counts so discontinuous language stretches don't align across segments.
        report = {"segments": len(rows), "missing_segments": sum(not row["final_count"] for _, row in rows)}
        for track in ("raw", "corrected"):
            scores = [score_transcript(ref["text"], row[track]) for ref, row in rows]
            words = sum(score["reference_words"] for score in scores)
            errors = sum(sum(score["word_edits"].values()) for score in scores)
            characters = [len(normalize(ref["text"]).replace(" ", "")) for ref, _ in rows]
            report[track] = {"wer": errors / words if words else None, "word_errors": errors, "words": words,
                             "cer": sum((score["cer"] or 0) * count for score, count in zip(scores, characters))
                             / sum(characters) if sum(characters) else None,
                             "terms": sum_occurrences([row[f"{track}_terms"] for _, row in rows]),
                             "critical_spans": sum_occurrences([row[f"{track}_critical_spans"] for _, row in rows])}
        by_language_metrics[language] = report

    # Contiguous transcript score includes extra captions outside all labeled intervals.
    reference_text = " ".join(segment["text"] for segment in segments)
    overall = {}
    for name, track in (("raw", raw_segments(finals)), ("corrected", finals)):
        hypothesis = " ".join(row["text"] for row in track)
        if len(reference_text) * len(hypothesis) <= 4_000_000:
            overall[name] = score_transcript(reference_text, hypothesis)
        else:
            # The legacy Python edit distance is quadratic. Long runs use aligned segment totals.
            overall[name] = {"status": "use_time_aligned_per_language_totals",
                             "reason": "whole_transcript_edit_distance_budget"}
    review = []
    seen = set()
    for caption in finals:
        for source in caption.get("source_segments", []):
            for edit in source.get("term_corrections", []):
                key = (source["start"], source["end"], edit.get("start"), edit.get("end"),
                       edit.get("original"), edit.get("replacement"))
                if key not in seen:
                    seen.add(key)
                    review.append({"source_start_s": source["start"], "source_end_s": source["end"],
                                   "caption_id": caption["id"], "edit": edit, "verdict": None})
    fields = ("first_in_window_interim_ms", "onset_to_first_final_ms", "end_to_last_final_ms",
              "start_offset_ms", "end_offset_ms")
    return {"overall": overall, "per_language": by_language_metrics, "segments": details,
            "outside_reference_captions": len(outside),
            "missing_reference_segments": sum(not row["final_count"] for row in details),
            "mean_absolute_boundary_error_ms": {field: (
                round(sum(abs(row[field]) for row in details if row[field] is not None)
                      / sum(row[field] is not None for row in details), 3)
                if any(row[field] is not None for row in details) else None)
                for field in ("start_offset_ms", "end_offset_ms")},
            "latency_ms": {field: stats([row[field] for row in details if row[field] is not None])
                           for field in fields[:3]},
            "correction_review_queue": review}


def diarization(reference, observed, *, duration_s):
    """10 ms DER using one global label assignment and scoring overlap with no collar."""
    from scipy.optimize import linear_sum_assignment

    frames = math.ceil(duration_s * 100)

    def masks(turns):
        result = {}
        for turn in turns:
            key = turn["speaker"]
            track = result.setdefault(key, np.zeros(frames, dtype=bool))
            track[max(0, math.floor(turn["start_s"] * 100)):min(frames, math.ceil(turn["end_s"] * 100))] = True
        return result

    expected = masks(reference)
    predicted = masks(observed)
    matrix = np.array([[np.count_nonzero(want & got) if key != "unknown" else 0
                        for key, got in predicted.items()] for want in expected.values()])
    matched = 0
    mapping = {}
    if matrix.size:
        rows, cols = linear_sum_assignment(matrix, maximize=True)
        matched = int(matrix[rows, cols].sum())
        mapping = {list(predicted)[col]: list(expected)[row] for row, col in zip(rows, cols) if matrix[row, col]}
    ref_count = sum(expected.values(), start=np.zeros(frames, dtype=int))
    hyp_count = sum(predicted.values(), start=np.zeros(frames, dtype=int))
    miss = int(np.maximum(0, ref_count - hyp_count).sum())
    false = int(np.maximum(0, hyp_count - ref_count).sum())
    confusion = int(np.minimum(ref_count, hyp_count).sum()) - matched
    denominator = int(ref_count.sum())
    overlap_reference = ref_count > 1
    overlap_speaker_frames = int(ref_count[overlap_reference].sum())
    overlap_matches = sum(int((expected[label] & predicted[key] & overlap_reference).sum())
                          for key, label in mapping.items())
    return {"der": (miss + false + confusion) / denominator if denominator else None,
            "attribution_recall": matched / denominator if denominator else None,
            "missed_speaker_ms": miss * 10, "false_alarm_speaker_ms": false * 10,
            "speaker_confusion_ms": confusion * 10, "reference_speaker_ms": denominator * 10,
            "unknown_speaker_ms": int(predicted["unknown"].sum()) * 10 if "unknown" in predicted else 0,
            "reference_overlap_speaker_ms": overlap_speaker_frames * 10,
            "overlap_attribution_recall": overlap_matches / overlap_speaker_frames if overlap_speaker_frames else None,
            "speaker_mapping": mapping}


def switch_events(reference, observed, *, tolerance_s=0.25):
    """Match direct, non-overlapping speaker handoffs by time; gaps or overlaps start new turns."""
    def boundaries(turns):
        turns = sorted(turns, key=lambda turn: (turn["start_s"], turn["end_s"]))
        return [right["start_s"] for left, right in zip(turns, turns[1:])
                if left["speaker"] != right["speaker"] and "unknown" not in (left["speaker"], right["speaker"])
                and 0 <= right["start_s"] - left["end_s"] <= tolerance_s]

    return match_boundaries(boundaries(reference), boundaries(observed), tolerance_s)


def match_boundaries(reference, observed, tolerance_s):
    """One-to-one timestamp matches within a fixed tolerance."""
    pairs = sorted((abs(x - y), i, j) for i, x in enumerate(reference) for j, y in enumerate(observed)
                   if abs(x - y) <= tolerance_s)
    matched_reference, matched_observed = set(), set()
    for _, i, j in pairs:
        if i not in matched_reference and j not in matched_observed:
            matched_reference.add(i)
            matched_observed.add(j)
    matches = len(matched_reference)
    return {"tolerance_ms": round(tolerance_s * 1000), "reference": len(reference),
            "observed": len(observed), "matched": matches,
            "precision": matches / len(observed) if observed else None,
            "recall": matches / len(reference) if reference else None}


def voiceprint_trials(expected, observed):
    """Score pre-labeled, consented identity windows without anonymous-label remapping."""
    counts = Counter()
    for trial in expected:
        matching = [(overlap(trial, candidate), -index, candidate["speaker"])
                    for index, candidate in enumerate(observed) if overlap(trial, candidate) > 0]
        if not matching:
            counts["unobserved_trials"] += 1
            continue
        label = max(matching)[2]
        want = trial["speaker"]
        if label == want:
            counts["correct_unknown" if want == "unknown" else "correct_identification"] += 1
        else:
            counts["missed_identification" if label == "unknown" else "false_identification"] += 1
    return {"trials": len(expected), **{key: counts[key] for key in (
        "correct_unknown", "correct_identification", "missed_identification",
        "false_identification", "unobserved_trials")}}


def correction_review_metrics(queue):
    """Report adjudicated precision separately from the unreviewed denominator."""
    verdicts = Counter(item.get("verdict") for item in queue)
    if set(verdicts) - {"correct", "incorrect", "uncertain", None}:
        raise ValueError("Unknown correction verdict")
    adjudicated = verdicts["correct"] + verdicts["incorrect"]
    return {"candidates": len(queue), "correct": verdicts["correct"],
            "incorrect": verdicts["incorrect"], "uncertain": verdicts["uncertain"],
            "unreviewed": verdicts[None], "reviewed_precision": (
                verdicts["correct"] / adjudicated if adjudicated else None)}
