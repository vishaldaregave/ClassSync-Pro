"""Phase 08 regression coverage for source fidelity, multilingual routing and persistence."""

import json
from io import BytesIO
from zipfile import ZipFile

import pytest

from backend.service.server import App, DeepSeek
from backend.service.academic_evidence import exact_evidence, lecture_rows, retrieve, sentence_spans, words
from backend.service.study_generation import concepts


def test_indic_words_and_segmentation_preserve_programming_syntax():
    text = 'डॉ. राव ने 5.0 Ω लिखा।फिर `queue.pop()` चलाया॥ कॅश रिकामी नाही.'
    assert list(sentence_spans(text)) == [
        'डॉ. राव ने 5.0 Ω लिखा।', 'फिर `queue.pop()` चलाया॥', 'कॅश रिकामी नाही.',
    ]
    assert words('कॅश, प्रतिरोध, मूल्ये और CPU') == ['कॅश', 'प्रतिरोध', 'मूल्ये', 'और', 'cpu']


def test_retrieval_matches_indic_terms_and_cross_script_aliases():
    rows = lecture_rows([{"id": 8, "text": "यह अध्याय नेटवर्क के बारे में है।"},
                         {"id": 9, "text": "कॅशमध्ये वापरलेली मूल्ये साठवतात।"},
                         {"id": 12, "text": "कैश में बार-बार पढ़ा गया डेटा रखते हैं।"}])
    assert [row["line_id"] for row in retrieve(rows, 'कैश के बारे में बताइए', 500)] == [9, 12]
    assert [row["line_id"] for row in retrieve(rows, 'What is a cache?', 500)] == [9, 12]
    assert retrieve(rows, 'के बारे में क्या है?', 500) == []
    assert retrieve(rows, 'कोणती मूल्ये?', 500)[0]['line_id'] == 9


def test_evidence_never_normalizes_source_quote_or_timestamp(monkeypatch):
    quote = 'Mutex  concurrent प्रवेश की अनुमति नहीं देता।'
    rows = [{"id": 4, "ts": "00:11", "start": 11.25, "text": quote}]
    row = lecture_rows(rows)[0]
    assert exact_evidence({"line_id": 4, "quote": quote.replace("  ", " ")}, {4: row}) is None
    adapter = DeepSeek()
    monkeypatch.setattr(adapter, '_chat', lambda *args, **kwargs: {
        "evidence": [{"line_id": 1, "quote": "प्रवेश की अनुमति"}], "answer": "Invented answer"})
    assert adapter.ask(rows, 'Mutex क्या करता है?') == {
        "answer": quote, "cites": [{"line_id": 4, "start": 11.25, "ts": "00:11", "text": quote}]
    }


def test_concepts_preserve_equations_code_and_polarity():
    text = 'प्रतिरोध 5.0 Ω से ऊपर नहीं बढ़ाना है। `queue.pop()` रिकाम्या queue वर चालवू नका॥ V = I * R लागू होते।'
    entries = concepts([{"id": 17, "ts": "00:19", "start": 19, "text": text}], "quiz")
    assert [item["answer"] for item in entries] == ["5.0 Ω", "`queue.pop()`", "V = I * R"]
    assert all(item["cloze"].replace("＿＿＿", item["answer"]) == item["quote"] for item in entries)
    assert 'नहीं' in entries[0]['cloze'] and 'नका' in entries[1]['cloze']
    assert all(item["line_id"] == 17 and item["ts"] == "00:19" for item in entries)


def test_summary_rejects_invented_claims_and_unsupported_language(monkeypatch):
    adapter = DeepSeek()
    replies = iter([{"selected": [99], "summary": "Invented"}, {"selected": [1], "summary": "Invented"}])
    monkeypatch.setattr(adapter, '_chat', lambda *args, **kwargs: next(replies))
    rows = [{"id": 5, "text": "येथे cache रिकामी नाही।", "ts": "00:04", "start": 4}]
    result = adapter.summarize(rows, lang="mr-IN")
    assert result["summary_language"] == "mr"
    assert result["summary"].startswith("व्याख्यानातील मुख्य मुद्दे")
    assert result["key_points"] == [rows[0]["text"]]
    assert result["summary_citations"][0]["quote"] == rows[0]["text"]
    with pytest.raises(ValueError, match="Unsupported summary language"):
        adapter.summarize(rows, lang="zh-Hans")


@pytest.mark.asyncio
async def test_course_tutor_uses_owned_uploads_syllabus_and_lecture(monkeypatch, tmp_path):
    import pymupdf
    from aiohttp import FormData
    from aiohttp.test_utils import TestClient, TestServer
    from accounts import db
    from syllabus import save_syllabus

    monkeypatch.setenv('STORAGE_BACKEND', 'local')
    monkeypatch.setenv('RECORDS_DIR', str(tmp_path))
    monkeypatch.setenv('EECLASS_DB_DSN', f"sqlite:///{tmp_path / 'accounts.db'}")
    monkeypatch.setenv('LLM_PROVIDER', 'ollama')
    monkeypatch.setenv('LLM_BASE_URL', 'http://127.0.0.1:11434/v1')
    monkeypatch.setenv('LLM_MODEL', 'qwen2.5:3b')
    db.reset_db_connection()

    def pick_first(_self, _prompt, payload, **_kwargs):
        source = next((line.partition("] ")[2] for line in payload.splitlines() if line.startswith("[1|")), "")
        return {"evidence": [{"line_id": 1, "quote": source}], "selected": [1]}

    monkeypatch.setattr(DeepSeek, "_chat", pick_first)
    monkeypatch.setattr(DeepSeek, "_local_model_available", lambda self: True)
    corpus = tmp_path / "fixture"
    corpus.mkdir()
    lecture = "Mutex prevents simultaneous entry."
    (corpus / "meta.json").write_text(json.dumps({"owner": "owner", "title": "Systems"}), encoding="utf-8")
    (corpus / "transcript.jsonl").write_text(json.dumps({"id": 9, "ts": "00:07", "start": 7, "text": lecture}) + "\n",
                                             encoding="utf-8")
    syllabus = "Scheduler रांगेत processes ठेवतो।"
    save_syllabus(str(tmp_path), "Systems", {"scope": syllabus})
    documents = []
    pdf_text = "Voltage stays below 5.0 V."
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), pdf_text)
        documents.append(("notes.pdf", pdf.tobytes(), "Voltage", pdf_text))
    for filename, member, tag, keyword, quote in [
        ("notes.docx", "word/document.xml", "w:p", "प्रतिरोध", "प्रतिरोध 5.0 Ω पेक्षा वाढवू नका।"),
        ("slides.pptx", "ppt/slides/slide1.xml", "a:p", "thread", "A thread uses `queue.pop()` only once."),
    ]:
        packed = BytesIO()
        with ZipFile(packed, "w") as package:
            package.writestr(member, f"<{tag}>{quote}</{tag}>")
        documents.append((filename, packed.getvalue(), keyword, quote))

    try:
        app = App()
        app.token = "phase08-owner"
        foreign_token, _ = app.accounts.register("phase08-student@example.test", "Student", "TestOnly123!")
        headers = {"X-Token": app.token}
        async with TestClient(TestServer(app.build())) as client:
            cases = [("Mutex", lecture, "transcript"), ("Scheduler", syllabus, "syllabus")]
            file_ids = []
            for filename, content, keyword, quote in documents:
                form = FormData()
                form.add_field("file", content, filename=filename)
                upload = await client.post("/api/class/files", data=form, headers=headers)
                assert upload.status == 200
                file_ids.append((await upload.json())["id"])
                cases.append((keyword, quote, "document"))
            for keyword, quote, source_type in cases:
                response = await client.post("/api/ask", headers=headers, json={
                    "name": "Systems", "question": keyword, "file_ids": file_ids})
                assert response.status == 200
                result = await response.json()
                assert result["answer"] == quote
                assert result["cites"][0]["source_type"] == source_type
                if source_type == "transcript":
                    assert (result["cites"][0]["sid"], result["cites"][0]["line_id"],
                            result["cites"][0]["ts"]) == ("fixture", 9, "00:07")
            denied = await client.post("/api/ask", headers={"X-Token": foreign_token},
                                       json={"name": "Systems", "question": "Voltage", "file_ids": file_ids})
            assert denied.status == 403

            invalid = await client.post("/api/summarize", headers=headers, json={"sid": "fixture", "lang": "zh-Hans"})
            assert invalid.status == 400
            generated = await client.post("/api/summarize", headers=headers, json={
                "sid": "fixture", "lang": "hi", "lines": [{"text": "Forged replacement"}]})
            assert generated.status == 200
            result = await generated.json()
            assert result["summary_citations"][0]["quote"] == lecture
            saved = await client.post("/api/transcript/fixture/summary", headers=headers, json=result)
            assert saved.status == 200
            reopened = await client.get("/api/transcript/fixture/summary", headers=headers)
            assert (await reopened.json())["summary_citations"] == result["summary_citations"]
    finally:
        db.reset_db_connection()
