"""Evaluate local transcript rules and optionally run the installed Ollama model."""

import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


TERM_CASES = (
    ("CPU cash memory reduces latency.", "CPU Cache memory reduces latency."),
    ("Cash memory was the name of the film.", "Cash memory was the name of the film."),
    ("The database uses my sequel.", "The database uses MySQL."),
    ("My sequel won a prize. The database was offline.", "My sequel won a prize. The database was offline."),
    ("The Python model uses pie torch.", "The Python model uses PyTorch."),
    ("The baker showed a pie torch.", "The baker showed a pie torch."),
    ("A thread in a dead lock holds a resource.", "A thread in a Deadlock holds a resource."),
    ("A dead lock on the garden shed.", "A dead lock on the garden shed."),
    ("CPU scheduling here is round robbin.", "CPU scheduling here is Round Robin."),
    ("They played round robbin at the park.", "They played round robbin at the park."),
    ("The processor exposes see pee you metrics.", "The processor exposes CPU metrics."),
    ("They spoke about a sea and a view.", "They spoke about a sea and a view."),
)
TERMS = ["Cache memory", "MySQL", "PyTorch", "Deadlock", "Round Robin", "CPU"]
HIGHLIGHT_CASES = (
    ("Cache memory is defined as fast local storage.", {"cache memory", "is defined as"}),
    ("Submit the assignment due next Monday.", {"submit the assignment", "due next monday"}),
    ("V = I * R will be on the exam.", {"v = i * r", "on the exam"}),
    ("The lab is rescheduled.", {"lab is rescheduled"}),
    ("The lab is not cancelled.", set()),
    ("We talked after the exam.", set()),
)


def rule_quality(Highlighter, TermFixer):
    fixer = TermFixer(TERMS, include_builtin=False)
    true = false = missed = negatives = positives = 0
    for source, expected in TERM_CASES:
        _, result, _ = fixer.fix(source)
        positives += source != expected
        negatives += source == expected
        true += result == expected and source != expected
        false += result != expected and result != source
        missed += source != expected and result != expected
    highlight_true = highlight_false = highlight_missed = 0
    for text, expected in HIGHLIGHT_CASES:
        engine = Highlighter()
        engine.set_terms(["cache memory"])
        _, _, reasons = engine.judge(text)
        actual = {span["text"].casefold() for span in engine.spans(text, reasons)}
        highlight_true += len(actual & expected)
        highlight_false += len(actual - expected)
        highlight_missed += len(expected - actual)
    return {"term_true": true, "term_false": false, "term_missed": missed, "term_negative_cases": negatives,
            "term_precision": true / max(1, true + false), "term_recall": true / positives,
            "term_false_positive_rate": sum(fixer.fix(source)[1] != source for source, expected in TERM_CASES
                                            if source == expected) / negatives,
            "target_term_errors": missed, "target_term_count": positives,
            "highlight_true": highlight_true, "highlight_false": highlight_false,
            "highlight_missed": highlight_missed,
            "highlight_precision": highlight_true / max(1, highlight_true + highlight_false),
            "highlight_recall": highlight_true / max(1, highlight_true + highlight_missed)}


def lecture(minutes):
    topics = (
        "Temporal locality means recently accessed data is likely to be accessed again.",
        "A page table maps virtual pages to physical frames. The TLB caches address translations.",
        "The dirty bit records writes to a cache line. A write-back cache defers memory writes until eviction.",
    )
    count = minutes * 2
    return [{"id": index + 1, "start": index * 30, "ts": f"{index // 2:02}:{(index % 2) * 30:02}",
             "text": topics[index * 3 // count]} for index in range(count)]


def timed(label, activity, summarize):
    start = time.perf_counter()
    try:
        result = summarize(activity())
    except Exception as exc:
        result = {"error": str(exc)}
    print(json.dumps({"probe": label, "elapsed_seconds": round(time.perf_counter() - start, 3), **result}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama", action="store_true")
    parser.add_argument("--minutes", type=int, nargs="*", default=[15, 30, 60, 90])
    args = parser.parse_args()
    from backend.service.highlight import Highlighter
    from backend.service.term_fix import TermFixer
    print(json.dumps(rule_quality(Highlighter, TermFixer)), flush=True)
    if not args.ollama:
        return
    os.environ.update(LLM_PROVIDER="ollama", LLM_BASE_URL="http://127.0.0.1:11434/v1", LLM_MODEL="qwen2.5:3b")
    from backend.service.server import DeepSeek
    adapter = DeepSeek()
    if not adapter.ready:
        parser.exit(2, adapter.unavailable_reason + "\n")
    for minutes in args.minutes:
        rows = lecture(minutes)

        def coverage(result):
            excerpts = " ".join(row["quote"] for section in result["evidence_sections"] for row in section["evidence"]).lower()
            summary = result["summary"].lower()
            phrases = ["temporal locality", "tlb", "dirty bit"]
            return {"transcript_lines": len(rows), "sections": len(result["evidence_sections"]),
                    "verbatim_evidence_mentions": [phrase in excerpts for phrase in phrases],
                    "synthesis_mentions": [phrase in summary for phrase in phrases]}

        timed(f"summary-{minutes}m", lambda: adapter.summarize(rows, title="Computer architecture"), coverage)
    study_rows = lecture(3)
    for mode in ("flashcards", "quiz"):
        timed(mode, lambda: adapter.study(study_rows, mode), lambda result: {"count": len(result[mode])})
    timed("tutor", lambda: adapter.ask(study_rows, "What does the TLB cache?"),
          lambda result: {"cites": len(result["cites"]), "answer": result["answer"]})
    timed("tutor-uncovered", lambda: adapter.ask(study_rows, "Photosynthesis?"),
          lambda result: {"cites": len(result["cites"]), "answer": result["answer"]})


if __name__ == "__main__":
    main()
