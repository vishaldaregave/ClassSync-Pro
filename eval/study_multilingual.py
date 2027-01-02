"""Phase 08 loopback Qwen evaluation through the ClassSync API."""

import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.study_quality import api, probe

# Authored fixtures with structural checks. No independently reviewed labels.
FIXTURES = {
    "en": ("Do not increase the resistance above 5.0 Ω. The equation is V = I * R.",
           "A cache stores recently used values.", "What does the cache store?"),
    "hi": ("प्रतिरोध को 5.0 Ω से ऊपर नहीं बढ़ाना है। वोल्टेज का सूत्र V = I * R है।",
           "कैश में हाल ही में पढ़े गए मान रखे जाते हैं।", "कैश में कौन से मान रखे जाते हैं?"),
    "mr": ("रोध 5.0 Ω पेक्षा जास्त वाढवू नका। व्होल्टेजचे समीकरण V = I * R आहे।",
           "कॅशमध्ये अलीकडे वापरलेली मूल्ये साठवली जातात।", "कॅशमध्ये कोणती मूल्ये साठवली जातात?"),
    "mixed": ("Retry count 3 से ज़्यादा नहीं होना चाहिए। `queue.pop()` रिकाम्या queue वर चालवू नका॥",
              "Mutex दोन threads ना एकाच critical section मध्ये प्रवेश करू देत नाही।",
              "Mutex मुळे कोणता प्रवेश थांबतो?"),
}


async def evaluate(root):
    os.environ.update(RECORDS_DIR=str(root), EECLASS_DB_DSN=f"sqlite:///{root / 'accounts.db'}",
                      LLM_PROVIDER="ollama", LLM_MODEL="qwen2.5:3b",
                      LLM_BASE_URL="http://127.0.0.1:11434/v1", ALLOW_CROSS_BORDER_TRANSFER="false",
                      STORAGE_BACKEND="local")
    from backend.service.server import App
    from backend.service.academic_evidence import sentence_spans
    from accounts import db

    app = App()
    app.token = "phase08-local-evaluation"
    headers = {"X-Token": app.token}

    try:
        async with TestClient(TestServer(app.build())) as client:
            loop = asyncio.get_running_loop()
            async def measure(label, path, body, expected):
                async def call():
                    response = await client.post(path, headers=headers, json=body)
                    result = await response.json()
                    return response.status, result

                def run():
                    status, result = asyncio.run_coroutine_threadsafe(call(), loop).result()
                    runner = next((item for item in api(11434, "ps")["models"]
                                   if item["name"] == "qwen2.5:3b"), {})
                    return {"status": status, "expected_sentences": list(expected), "result": result,
                            "runner_vram_bytes": runner.get("size_vram"),
                            "runner_model_bytes": runner.get("size")}

                await asyncio.to_thread(probe, "qwen2.5:3b", label, run)

            for language, (first, second, question) in FIXTURES.items():
                rows = [{"id": 7, "ts": "00:05", "start": 5, "text": first},
                        {"id": 12, "ts": "00:21", "start": 21, "text": second}]
                expected = [*sentence_spans(first), *sentence_spans(second)]
                await measure(f"{language}:summary", "/api/summarize",
                              {"lines": rows, "lang": "en" if language == "mixed" else language}, expected)
                for mode in ("flashcards", "quiz"):
                    await measure(f"{language}:{mode}", "/api/study", {"mode": mode, "lines": rows}, expected)
                await measure(f"{language}:ask", "/api/ask", {"lines": rows, "question": question}, [second])
    finally:
        db.reset_db_connection()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="classsync-phase08-") as directory:
        asyncio.run(evaluate(Path(directory)))
