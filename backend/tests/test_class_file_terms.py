from backend.service.class_files import contextual_keyterms, extract_keyterms, lexical_index
from backend.service.highlight import Highlighter
from backend.service.server import App, Session, _bounded_hotwords, _parse_hotwords
from unittest.mock import patch


def test_keyterm_extraction_keeps_explicit_phrases_and_acronyms():
    text = (
        "Key terms: eigenvalue, QR decomposition, SVD\n"
        "The QR decomposition is used to compute an eigenvalue.\n"
        "SVD reduces a matrix into singular values.\n"
    )
    terms = extract_keyterms("linear algebra notes.pdf", text)
    assert {"eigenvalue", "QR decomposition", "SVD"} <= set(terms)
    assert lexical_index("linear algebra notes.pdf", text)["keyterms"] == terms


def test_keyterm_extraction_preserves_indic_and_mixed_script_phrases():
    text = (
        "Glossary: डेटा संरचना, कंप्यूटर नेटवर्क, संगणक प्रणाली, Graph Neural Network, क़दम\n"
        "गणित में eigenvalue और डेटा संरचना का उपयोग होता है।\n"
    )
    terms = extract_keyterms("संगणक अभियांत्रिकी.pdf", text)

    assert {
        "डेटा संरचना",
        "कंप्यूटर नेटवर्क",
        "संगणक प्रणाली",
        "Graph Neural Network",
        "क़दम",
    } <= set(terms)
    assert any("\u093c" in term for term in terms)


def test_indic_course_matching_uses_unicode_words_without_normalizing_text():
    files = [{"id": "systems", "name": "संगणक प्रणाली Unit 1.pdf"}]
    indexes = {"systems": {"topic": "संगणक प्रणाली", "keyterms": ["डेटा संरचना"]}}

    assert contextual_keyterms("संगणक प्रणाली", indexes, files) == ["डेटा संरचना"]


def test_material_vocabulary_only_uses_course_matched_documents():
    files = [
        {"id": "os", "name": "Operating Systems Unit 1.pdf"},
        {"id": "chem", "name": "Organic Chemistry notes.pdf"},
    ]
    indexes = {
        "os": {"topic": "Operating Systems", "keyterms": ["deadlock", "semaphore"]},
        "chem": {"topic": "Organic Chemistry", "keyterms": ["benzene"]},
    }
    assert contextual_keyterms("Operating Systems", indexes, files) == ["deadlock", "semaphore"]
    assert contextual_keyterms("Operating Systems", {"chem": indexes["chem"]}, files) == []


def test_hotword_parser_preserves_phrases_and_legacy_space_lists():
    assert _parse_hotwords("cache memory, QR decomposition\nSVD") == [
        "cache memory", "QR decomposition", "SVD"
    ]
    assert _parse_hotwords("Fourier Lagrange eigenvalue") == ["Fourier", "Lagrange", "eigenvalue"]


def test_whisper_hotword_merge_is_deduplicated_bounded_and_course_first():
    hotwords = _bounded_hotwords(
        ["QR decomposition", "डेटा संरचना"],
        ["QR decomposition", "Graph Neural Network"],
        ["generic one", "generic two", "generic three"],
        max_terms=4,
        max_chars=60,
    )

    assert hotwords == "QR decomposition, डेटा संरचना, Graph Neural Network"


def test_reference_terms_bias_and_highlight_but_do_not_autocorrect(tmp_path):
    session = Session.__new__(Session)
    session.cfg = {
        "asr": {
            "hotwords": "global",
            "_course_hotwords": "cache memory,QR decomposition",
            "terms": ["SQL"],
            "_material_keyterms": ["attention mechanism"],
            "cloud_hotwords": False,
            "greek_symbols": False,
            "accent_fuzzy": True,
        },
        "server": {"records_dir": str(tmp_path)},
    }
    session.user_key = "owner"
    session.title = "Lecture 1"
    session.course_name = "Algorithms"
    session.subjects = []
    session.hl = Highlighter()

    with patch("backend.service.server.load_learned_terms", return_value=["LRU cache"]):
        session._build_term_lists()

    keyterms = session.cfg["asr"]["_deepgram_keyterms"]
    assert keyterms[:2] == ["cache memory", "QR decomposition"]
    assert "attention mechanism" in keyterms
    assert "attention mechanism" in session.cfg["asr"]["_whisper_hotwords"]
    assert "QR decomposition" in session.cfg["asr"]["_whisper_hotwords"]
    assert {"cache memory", "QR decomposition", "global", "SQL", "LRU cache"} <= set(session.tfix.terms)
    assert "attention mechanism" not in session.tfix.terms
    spans = session.hl.spans("The QR decomposition uses an attention mechanism.", [])
    assert [span["text"] for span in spans] == ["QR decomposition", "attention mechanism"]


def test_recording_attaches_only_account_owned_course_material_vocabulary(tmp_path):
    app = App.__new__(App)
    app._records_root = lambda: str(tmp_path)
    app._read_account_json = lambda _request, name, default: {
        "class_files": [
            {"id": "os", "name": "Operating Systems Unit 1.pdf"},
            {"id": "chem", "name": "Organic Chemistry.pdf"},
        ],
        "class_files_index": {
            "os": {"topic": "Operating Systems", "keyterms": ["semaphore", "deadlock"]},
            "chem": {"topic": "Organic Chemistry", "keyterms": ["benzene"]},
        },
    }.get(name, default)
    session = type("Recording", (), {
        "title": "Lecture 2",
        "course_name": "Operating Systems",
        "subjects": [],
        "cfg": {"asr": {}},
    })()

    app._recording_reference_terms(object(), session)

    assert session.cfg["asr"]["_material_keyterms"] == ["semaphore", "deadlock"]
