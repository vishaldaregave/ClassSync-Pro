"""Run real local course endpoints against two authored, timestamped lectures."""

import asyncio
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import zipfile
from io import BytesIO

from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.study_quality import FACTS


async def evaluate(root, modes):
    os.environ.update(RECORDS_DIR=str(root), EECLASS_DB_DSN=f"sqlite:///{root / 'accounts.db'}",
                      LLM_PROVIDER="ollama", LLM_MODEL="qwen2.5:3b",
                      LLM_BASE_URL="http://127.0.0.1:11434/v1", ALLOW_CROSS_BORDER_TRANSFER="false")
    from backend.service.server import App
    from syllabus import save_syllabus
    from PIL import Image, ImageDraw, ImageFont
    from aiohttp import FormData
    import pymupdf
    from accounts import db

    for lecture, facts in enumerate((FACTS[:12], FACTS[12:]), 1):
        directory = root / f"systems-{lecture}"
        directory.mkdir()
        (directory / "meta.json").write_text(json.dumps({"owner": "owner", "title": "Systems Lab"}), encoding="utf-8")
        rows = [{"id": index + 1, "start": index * 30, "ts": f"{index // 2:02}:{(index % 2) * 30:02}",
                 "text": facts[index * len(facts) // 120]} for index in range(120)]
        (directory / "transcript.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    shots = root / "systems-2" / "shots"
    shots.mkdir()
    image = Image.new("RGB", (1100, 110), "white")
    ImageDraw.Draw(image).text((20, 20), "A subnet mask identifies network address bits.",
                                font=ImageFont.truetype("arial.ttf", 40), fill="black")
    image.save(shots / "synthetic-board.png")
    save_syllabus(str(root), "Systems Lab", {"scope": "Memory management, networking, and relational database transactions."})
    server = App()
    server.token = "course-evaluation-owner"
    student, _ = server.accounts.register("course-probe@example.test", "Course Probe", "ProbeOnly123!")
    body = {"name": "Systems Lab", "lang": "en"}
    try:
        async with TestClient(TestServer(server.build())) as client:
            pdf = pymupdf.open()
            pdf.new_page().insert_text((36, 36), "A cache line stores a fixed-size block of memory.")
            files = [("notes.pdf", pdf.tobytes())]
            pdf.close()
            for filename, entry, text in [
                ("notes.docx", "word/document.xml", "A process control block records process state."),
                ("slides.pptx", "ppt/slides/slide1.xml", "A DNS resolver caches recent address lookups."),
            ]:
                packed = BytesIO()
                with zipfile.ZipFile(packed, "w") as archive:
                    archive.writestr(entry, f"<text>{text}</text>")
                files.append((filename, packed.getvalue()))
            file_ids = []
            for name, contents in files:
                form = FormData()
                form.add_field("file", contents, filename=name)
                uploaded = await client.post("/api/class/files", data=form, headers={"X-Token": server.token})
                result = await uploaded.json()
                if uploaded.status != 200 or "id" not in result:
                    raise RuntimeError(f"Document upload failed for {name}: {result}")
                file_ids.append(result["id"])
            access = await client.post("/api/course/summary", json=body, headers={"X-Token": student})
            print(json.dumps({"probe": "foreign-course", "status": access.status, "body": await access.json()}), flush=True)
            access = await client.post("/api/course/summary", json={**body, "file_ids": file_ids},
                                       headers={"X-Token": student})
            print(json.dumps({"probe": "foreign-documents", "status": access.status, "body": await access.json()}), flush=True)
            for mode in modes:
                started = time.perf_counter()
                response = await client.post(f"/api/course/{mode}", json={**body, "file_ids": file_ids},
                                             headers={"X-Token": server.token})
                payload = await response.json()
                print(json.dumps({"probe": mode, "status": response.status,
                                  "seconds": round(time.perf_counter() - started, 2), "result": payload}), flush=True)
    finally:
        db.reset_db_connection()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="classsync-course-quality-") as directory:
        asyncio.run(evaluate(Path(directory), ("summary",) if args.summary_only else ("summary", "mock")))
