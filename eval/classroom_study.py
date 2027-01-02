"""Run the existing Qwen study adapter on a classroom reference or a labeled authored control."""

import argparse
import json
import os
from pathlib import Path
import sys
import threading
import time

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.classroom_benchmark import fresh_output, load_manifest, metadata, write_report
from eval.replay_captions import gpu_usage
from eval.study_quality import FACTS, api

MODEL = "qwen2.5:3b"


def resources():
    workers = []
    processes = list(psutil.process_iter(["name", "ppid", "memory_info", "cpu_times"]))
    parents = {process.pid for process in processes if (process.info["name"] or "").casefold().startswith("ollama")}
    for process in processes:
        if process.pid in parents or ((process.info["name"] or "").casefold().startswith("llama-server")
                                      and process.info["ppid"] in parents):
            memory = process.info["memory_info"]
            cpu = process.info["cpu_times"]
            if memory and cpu:
                workers.append({"pid": process.pid, "rss_mib": round(memory.rss / 2**20, 2),
                                "cpu_seconds": round(cpu.user + cpu.system, 3)})
    memory = psutil.virtual_memory()
    return {"timestamp": time.monotonic(), "host_available_mib": round(memory.available / 2**20, 2),
            "ollama_processes": workers, "gpu_utilization_and_used_mib": gpu_usage()}


def run_probe(operation):
    stop = threading.Event()
    samples = []

    def monitor():
        while not stop.is_set():
            samples.append(resources())
            stop.wait(.5)

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    started = time.perf_counter()
    try:
        result = operation()
        error = None
    except (OSError, ValueError, PermissionError) as exc:
        result, error = None, str(exc)
    finally:
        seconds = time.perf_counter() - started
        stop.set()
        thread.join()
    gpu = [value for sample in samples for value in sample["gpu_utilization_and_used_mib"] or []]
    minimum_ram = min((sample["host_available_mib"] for sample in samples), default=None)
    cpu_samples = []
    for previous, current in zip(samples, samples[1:]):
        before = {row["pid"]: row["cpu_seconds"] for row in previous["ollama_processes"]}
        elapsed = current["timestamp"] - previous["timestamp"]
        cpu = sum(max(0, row["cpu_seconds"] - before[row["pid"]]) for row in current["ollama_processes"]
                  if row["pid"] in before)
        cpu_samples.append(round(100 * cpu / elapsed, 2))
    return {"seconds": round(seconds, 3), "result": result, "error": error, "sample_count": len(samples),
            "minimum_host_available_mib": minimum_ram,
            "peak_ollama_cpu_percent_one_core_basis": max(cpu_samples, default=None),
            "peak_sum_ollama_rss_mib": round(max((sum(row["rss_mib"] for row in sample["ollama_processes"])
                                                for sample in samples), default=0), 2),
            "peak_gpu_utilization_percent": max((item[0] for item in gpu), default=None),
            "peak_gpu_used_mib": max((item[1] for item in gpu), default=None)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--manifest", type=Path)
    sources.add_argument("--authored-control", action="store_true")
    parser.add_argument("output", type=Path)
    parser.add_argument("--max-items", type=int, choices=range(1, 16), default=10)
    parser.add_argument("--modes", nargs="+", choices=("summary", "flashcards", "quiz", "tutor"),
                        default=["summary", "flashcards", "quiz", "tutor"])
    parser.add_argument("--tutor-questions", type=Path, help="Private JSON array of exact questions")
    args = parser.parse_args()

    if args.manifest:
        manifest, _, info = load_manifest(args.manifest)
        header = metadata(manifest, info)
        rows = [{"id": row["id"], "start": row["start_s"], "text": row["text"]} for row in manifest["segments"]]
        questions = []
        language = manifest["recognition_language"]
        language = {"hi": "hi", "mr": "mr"}.get(language, "en")
    else:
        header = {"source_kind": "authored_transcript_control", "nominal_minutes": 60}
        rows = [{"id": index + 1, "start": index * 30, "text": FACTS[index * len(FACTS) // 120]}
                for index in range(120)]
        questions = ["What does a TLB cache?", "How does photosynthesis work?"]
        language = "en"
    if args.tutor_questions:
        questions = json.loads(args.tutor_questions.read_text(encoding="utf-8-sig"))
        if (not isinstance(questions, list) or len(questions) > 10 or
                any(not isinstance(item, str) or not 1 <= len(item.strip()) <= 500 for item in questions)):
            parser.error("Provide at most ten nonblank questions of 1-500 characters")
    for row in rows:
        minute, second = divmod(int(row["start"]), 60)
        row["ts"] = f"{minute:02d}:{second:02d}"
    if not rows:
        parser.error("Study benchmarking needs a transcript")
    os.environ.update(LLM_PROVIDER="ollama", LLM_MODEL=MODEL, LLM_BASE_URL="http://127.0.0.1:11434/v1",
                      STORAGE_BACKEND="local", ALLOW_CROSS_BORDER_TRANSFER="false")
    from backend.service.server import DeepSeek

    installed = {entry["name"] for entry in api(11434, "tags")["models"]}
    if MODEL not in installed:
        parser.error(f"{MODEL} must already be installed")
    runner_before = api(11434, "ps")["models"]
    adapter = DeepSeek()
    request = adapter.chat_schema
    model_batches = []

    def traced(system, user, schema, **kwargs):
        response = request(system, user, schema, **kwargs)
        model_batches.append({"input": json.loads(user), "model_output": response,
                              "stats": adapter.last_structured_stats})
        return response

    adapter.chat_schema = traced
    out = fresh_output(args.output)
    actions = {
        "summary": lambda: adapter.summarize(rows, lang=language),
        "flashcards": lambda: adapter.study(rows, "flashcards", max_items=args.max_items),
        "quiz": lambda: adapter.study(rows, "quiz", max_items=args.max_items),
        "tutor": lambda: [{"question": question, **adapter.ask(rows, question)} for question in questions],
    }
    for mode in args.modes:
        model_batches.clear()
        result = run_probe(actions[mode]) if mode != "tutor" or questions else {"status": "questions_required"}
        runner = next((item for item in api(11434, "ps")["models"] if item["name"] == MODEL), None)
        write_report(out / f"{mode}.json", {**header, **result, "model": MODEL, "input_rows": len(rows),
                     "model_batches": model_batches, "runner": runner,
                     "runner_already_loaded_at_start": any(item["name"] == MODEL for item in runner_before)})
    print(out)


if __name__ == "__main__":
    main()
