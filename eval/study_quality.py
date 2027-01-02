"""Reproducible, sequential local Ollama academic smoke comparison."""

import argparse
import json
import os
from pathlib import Path
import sys
import threading
import time
from urllib.request import Request, build_opener, ProxyHandler

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.academic_quality import lecture

FACTS = (
    "Temporal locality means recently accessed data is likely to be accessed again.",
    "Spatial locality means nearby memory addresses are likely to be accessed soon.",
    "A cache hit occurs when the requested data is already present in cache.",
    "A cache miss requires a lookup at a lower level of the memory hierarchy.",
    "The dirty bit records whether a cached block has been modified.",
    "A write-through cache updates main memory on every cache write.",
    "A write-back cache defers writes to main memory until eviction.",
    "Direct mapping assigns each block to exactly one cache line.",
    "A page table maps virtual pages to physical frames.",
    "The TLB caches recently used virtual-to-physical address translations.",
    "A page fault occurs when a referenced page is not resident in physical memory.",
    "Internal fragmentation means unused space exists within an allocated block.",
    "A mutex prevents multiple threads from entering the same critical section concurrently.",
    "Round-robin scheduling uses a fixed time quantum for runnable processes.",
    "A TCP handshake uses a SYN, SYN-ACK, and ACK exchange.",
    "A UDP datagram contains source and destination port numbers.",
    "A router forwards packets between distinct IP networks.",
    "A switch forwards Ethernet frames using destination MAC addresses.",
    "A DNS resolver maps domain names to network addresses.",
    "An IP subnet mask identifies the network bits of an address.",
    "A primary key uniquely identifies each row in a relational table.",
    "A foreign key references a key in another relational table.",
    "Atomicity means all changes of a transaction take effect or none do.",
    "Isolation prevents concurrent transactions from exposing unsafe intermediate results.",
)


def rich_lecture():
    return [{"id": index + 1, "start": index * 150, "ts": f"{index * 5 // 2:02}:{index % 2 * 30:02}",
             "text": fact} for index, fact in enumerate(FACTS)]


def api(port, path, payload=None):
    opener = build_opener(ProxyHandler({}))
    req = Request(f"http://127.0.0.1:{port}/api/{path}",
                  data=None if payload is None else json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=10) as response:
        return json.load(response)


def probe(model, label, fn, *, payload=None):
    stop = threading.Event()
    samples = []

    def sample():
        while not stop.is_set():
            samples.append(psutil.virtual_memory().used)
            stop.wait(0.5)

    watcher = threading.Thread(target=sample, daemon=True)
    watcher.start()
    started = time.perf_counter()
    try:
        result = fn()
        report = payload(result) if payload else result
    except (ValueError, OSError, PermissionError) as exc:
        report = {"error": str(exc)}
    finally:
        stop.set()
        watcher.join()
    print(json.dumps({"model": model, "probe": label, "seconds": round(time.perf_counter() - started, 3),
                      "sampled_peak_host_used_mib": round(max(samples, default=0) / 2**20), **report},
                     ensure_ascii=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", default=["qwen2.5:3b", "qwen3:4b", "qwen2.5:7b"])
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--rich", action="store_true", help="run the 24-concept authored fixture instead of the short fixture")
    parser.add_argument("--modes", nargs="+", choices=("flashcards", "quiz"), default=["flashcards", "quiz"])
    parser.add_argument("--startup-only", action="store_true", help="compare one small cold request and its warm repeat")
    args = parser.parse_args()
    os.environ.update(LLM_PROVIDER="ollama", LLM_BASE_URL=f"http://127.0.0.1:{args.port}/v1")
    from backend.service.server import DeepSeek

    installed = {entry["name"]: entry["size"] for entry in api(args.port, "tags")["models"]}
    before = api(args.port, "ps")["models"]
    if len(args.models) > 1 and before:
        parser.exit(2, "Unload the existing runner before starting a multi-model comparison.\n")
    rows = rich_lecture() if args.rich else lecture(3)
    for model in args.models:
        if model not in installed:
            print(json.dumps({"model": model, "skipped": "not installed"}), flush=True)
            continue
        if psutil.virtual_memory().available < installed[model] + 750 * 2**20 and not any(
                entry.get("name") == model for entry in before):
            print(json.dumps({"model": model, "skipped": "insufficient available physical RAM for CPU runner",
                              "available_mib": psutil.virtual_memory().available // 2**20}), flush=True)
            continue
        os.environ["LLM_MODEL"] = model
        adapter = DeepSeek()
        metrics = []
        native = adapter.chat_schema

        def tracked(*args, **kwargs):
            value = native(*args, **kwargs)
            metrics.append(getattr(adapter, "last_structured_stats", {}).copy())
            return value

        adapter.chat_schema = tracked
        try:
            if args.startup_only:
                schema = {"type": "object", "additionalProperties": False, "required": ["evidence"],
                          "properties": {"evidence": {"type": "string"}}}
                for phase in ("cold", "warm"):
                    probe(model, phase, lambda: {
                        "response": adapter.chat_schema(
                            "Return the exact sentence that answers the question as evidence.",
                            "The TLB caches address translations. What does the TLB cache?",
                            schema, max_tokens=60, think=False),
                        "stats": getattr(adapter, "last_structured_stats", None),
                    })
                continue
            for mode in args.modes:
                metrics.clear()
                def quality(result):
                    items = result[mode]
                    return {"generation": result["generation"], "items": items,
                            "timestamps": sorted({item["start"] for item in items}),
                            "runner": next((entry for entry in api(args.port, "ps")["models"]
                                            if entry.get("name") == model), None),
                            "calls": list(metrics)}
                probe(model, mode, lambda: adapter.study(rows, mode), payload=quality)
            if not args.rich:
                schema = {"type": "object", "additionalProperties": False, "required": ["en", "hi", "mr"],
                          "properties": {language: {"type": "string"} for language in ("en", "hi", "mr")}}
                probe(model, "multilingual-summary-smoke", lambda: {
                    "response": adapter.chat_schema(
                        "Summarize both facts in English (en), Hindi (hi), and Marathi (mr). Preserve TLB and CPU.",
                        "The TLB caches address translations. A CPU cache holds recently used data.", schema,
                        max_tokens=360, think=False),
                    "stats": adapter.last_structured_stats,
                })
                evidence_schema = {"type": "object", "additionalProperties": False, "required": ["evidence"],
                                   "properties": {"evidence": {"type": "string"}}}
                exact = "The TLB caches address translations."
                for question in ("What does the TLB cache?", "What is photosynthesis?"):
                    def check_answer():
                        result = adapter.chat_schema(
                            "Return the exact sentence that answers the question in evidence, or an empty string. Do not invent facts.",
                            f"Transcript: {exact}\nQuestion: {question}", evidence_schema, max_tokens=96, think=False)
                        expected = exact if "TLB" in question else ""
                        return {"question": question, "response": result,
                                "exact_pass": isinstance(result, dict) and result.get("evidence") == expected}
                    probe(model, "grounded-question-smoke", check_answer)
        finally:
            if not any(entry.get("name") == model for entry in before):
                api(args.port, "generate", {"model": model, "keep_alive": 0, "stream": False})
                for _ in range(20):
                    if not any(entry.get("name") == model for entry in api(args.port, "ps")["models"]):
                        break
                    time.sleep(0.25)


if __name__ == "__main__":
    main()
