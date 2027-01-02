import json

import pytest

from backend.service.server import App, DeepSeek, Session
from backend.service.server import split_caption_sentences
from backend.service.highlight import Highlighter
from backend.service.term_fix import TermFixer
from backend.translation.adapter import TranslationAdapter


def test_highlight_spans_survive_serialization():
    engine = Highlighter()
    engine.set_terms(['cache memory', 'memory'])
    text = 'Cache memory is defined as a small memory near the CPU.'
    kind, _, reasons = engine.judge(text)
    spans = json.loads(json.dumps(engine.spans(text, reasons)))
    assert kind == 'define'
    assert spans[0] == {'start': 0, 'end': 12, 'text': 'Cache memory', 'reason': 'course_term',
                        'category': 'terminology', 'score': 2}
    assert any(span['reason'] == 'definition' for span in spans)
    assert all(text[span['start']:span['end']] == span['text'] for span in spans)


def test_term_correction_uses_course_vocabulary():
    fixer = TermFixer(['Cache memory'], include_builtin=False)
    assert fixer.fix('CPU cash memory') == ('CPU cash memory', 'CPU Cache memory', [('cash memory', 'Cache memory')])
    assert fixer.fix('Cash memory') == ('Cash memory', 'Cash memory', [])
    assert fixer.fix('My sequel') == ('My sequel', 'My sequel', [])


def test_local_term_edits_are_contextual_and_reversible():
    fixer = TermFixer(['Round Robin', 'MySQL', 'CPU'], include_builtin=False)
    raw = 'The scheduling algorithm is round robbin.'
    original, text, edits = fixer.fix_with_details(raw)
    assert original == raw and text == 'The scheduling algorithm is Round Robin.'
    edit = edits[0]
    assert raw[edit['start']:edit['end']] == edit['original'] == 'round robbin'
    assert edit['method'] == 'contextual_alias' and edit['confidence'] == 0.9
    unclear = 'My sequel was a film. The database was offline.'
    assert fixer.fix(unclear) == (unclear, unclear, [])
    assert fixer.fix('The processor uses a see pee you.')[1].endswith('a CPU.')


def test_smart_segmentation_carries_original_sources():
    import threading

    session = Session.__new__(Session)
    session._seg_lock = threading.Lock()
    session._seg_stopping = False
    source = {'start': 1, 'end': 2, 'raw_text': 'cash memory', 'term_corrections': []}
    fragment = {'start': 1, 'end': 2, 'text': 'Cache memory', 'sid': 1, 'gap': 0, 'conf': 1,
                'provenance': {'source_segments': [source]}}
    session._seg_frags = [fragment]
    events = []
    session.emit = events.append
    session._emit_line = lambda *args, **kwargs: events.append(kwargs['provenance'])
    session._seg_apply([fragment], {'commit': [{'text': 'Cache memory.'}]})
    assert events[0] == {'source_segments': [source]}
    assert session._public_caption(events[0]) == {}


def test_caption_sentence_splitting_handles_periods_decimals_and_abbreviations():
    text = "The value is 3.14. For e.g. cache memory, it is fast. अगला विषय शुरू।"
    assert split_caption_sentences(text) == [
        "The value is 3.14.",
        "For e.g. cache memory, it is fast.",
        "अगला विषय शुरू।",
    ]


def test_corrected_highlight_offsets_match_live_and_reopened(tmp_path, monkeypatch):
    from types import SimpleNamespace

    original = 'Cache memory is defined as fast memory.'
    corrected = 'The CPU uses cache memory.'
    engine = Highlighter()
    engine.set_terms(['cache memory'])
    _, _, reasons = engine.judge(original)
    record = {'id': 1, 'text': original, 'raw_segment_text': 'Cash memory',
              'term_changes': [['Cash memory', 'Cache memory']],
              'highlight_spans': engine.spans(original, reasons)}
    (tmp_path / 'transcript.jsonl').write_text(json.dumps(record) + '\n', encoding='utf-8')
    session = Session.__new__(Session)
    session.cfg = {'asr': {'backend': 'whisper'}}
    session.corrector = SimpleNamespace(correct=lambda *args, **kwargs: corrected)
    session._correction_topic = lambda: None
    session.rec = SimpleNamespace(dir=tmp_path)
    messages = []
    session.emit = messages.append
    session._ai_correct(1, '00:01', original, record['highlight_spans'])

    app = App.__new__(App)
    monkeypatch.setattr(app, '_session_dir', lambda _: tmp_path)
    _, lines = app._load_lines('fixture')
    expected = [{'start': 13, 'end': 25, 'text': 'cache memory', 'reason': 'course_term',
                 'category': 'terminology', 'score': 2}]
    assert messages[0]['highlight_spans'] == lines[0]['highlight_spans'] == expected
    assert lines[0]['raw_segment_text'] == record['raw_segment_text']
    assert lines[0]['term_changes'] == record['term_changes']


def test_academic_spans_prioritize_actions_and_bound_repetition():
    engine = Highlighter()
    engine.set_terms(['cache memory'])
    text = 'Submit the assignment due next Monday at 5 pm. V = I * R is on the exam.'
    _, _, reasons = engine.judge(text)
    spans = engine.spans(text, reasons)
    assert [(span['text'], span['category']) for span in spans] == [
        ('Submit the assignment', 'assignment'), ('due next Monday at 5 pm', 'deadline'),
        ('V = I * R', 'formula'), ('on the exam', 'exam')]
    assert not engine.spans('The lab is not cancelled.', [])
    repeated = 'Cache memory reduces average memory access time.'
    engine.judge(repeated, 10)
    _, _, reasons = engine.judge(repeated, 20)
    assert engine.spans(repeated, reasons)[0]['category'] == 'repeated_concept'


def test_llm_study_checks_answer_indexes_and_citations(monkeypatch):
    adapter = DeepSeek()
    example = {'id': 2, 'ts': '00:12', 'start': 12, 'text': 'A cache stores recently used values.'}
    question = {'question': 'What does a cache store?', 'distractors': ['Deleted files', 'App licenses', 'CPU registers'],
                'topic': 'Cache', 'difficulty': 'easy', 'concept_id': '2:0'}
    monkeypatch.setattr(adapter, 'chat_schema', lambda *args, **kwargs: {'items': [
        {**question, 'distractors': ['A', 'a!', 'B']}, {**question, 'concept_id': '9:0'},
        {**question, 'difficulty': 'unknown'}, question, question]})
    output = adapter.study([example], 'quiz')
    result = output['quiz']
    assert len(result) == 1 and result[0]['start'] == 12 and result[0]['ts'] == '00:12'
    assert result[0]['options'][result[0]['answer']] == 'recently used values'
    assert output['generation']['rejections'] == {
        'duplicate_options': 1, 'unknown_concept': 1, 'invalid_fields': 1}
    assert output['generation']['deduplicated'] == 1
    assert result[0]['id'] == adapter.study([example], 'quiz')['quiz'][0]['id']
    monkeypatch.setattr(adapter, '_chat', lambda *args, **kwargs: {'evidence': [
        {'line_id': 9, 'quote': example['text']}, {'line_id': 1, 'quote': 'invented quote'},
        {'line_id': 1, 'quote': example['text']}]})
    assert adapter.ask([example], 'What does the cache store?')['cites'] == [
        {'line_id': 2, 'ts': '00:12', 'start': 12, 'text': example['text']}]


def test_study_retries_malformed_json_and_tutor_abstains_without_evidence(monkeypatch):
    adapter = DeepSeek()
    monkeypatch.setattr(adapter, 'base_url', 'http://localhost:11434/v1')
    line = {'id': 1, 'text': 'A page table maps virtual pages to frames.', 'ts': '01:00', 'start': 60}
    calls = []

    def invalid(*args, **kwargs):
        calls.append(args)
        return 'not JSON'

    monkeypatch.setattr(adapter, '_chat', invalid)
    assert adapter.ask([line], 'Photosynthesis?')['cites'] == []
    assert not calls
    monkeypatch.setattr(adapter, 'chat_schema', invalid)
    result = adapter.study([line], 'flashcards')
    assert result['generation']['status'] == 'failed' and result['generation']['retry_calls'] == 1
    assert len(calls) == 2


def test_study_recovers_only_missing_concepts_and_stops_on_cancel(monkeypatch):
    import json
    from backend.service.study_generation import generate_study
    lines = [{'id': 1, 'text': 'Cache memory stores recently used values.'},
             {'id': 2, 'text': 'The TLB caches virtual address translations.'},
             {'id': 3, 'text': 'Cache memory stores recently used values.'}]
    batches = []

    def request(prompt, payload, schema, timeout):
        ids = [source['concept_id'] for source in json.loads(payload)]
        batches.append(ids)
        key = ids[0]
        return {'items': [{'concept_id': key, 'topic': 'Memory', 'difficulty': 'easy', 'type': 'definition',
                           'question': ('What does cache memory store?' if key == '1:0' else 'What does the TLB cache?')}]}

    result = generate_study(lines, 'flashcards', request)
    assert batches == [['1:0', '2:0'], ['2:0']]
    assert result['generation']['status'] == 'complete' and result['generation']['repaired'] == 1
    assert len(result['flashcards']) == 2
    assert generate_study(lines, 'flashcards', request, is_cancelled=lambda: True)['generation']['status'] == 'cancelled'


def test_lecture_summary_chunks_preserve_coverage_and_timestamps(monkeypatch):
    adapter = DeepSeek()
    adapter.max_input_chars = 1800
    transcript = [{'id': index, 'ts': f'00:{index:02}', 'text': f'fact-{index} ' + 'notes ' * 40}
                  for index in range(1, 19)]
    calls = []

    def summarize(prompt, payload, *, json_object, max_tokens, retries):
        assert json_object
        assert max_tokens and retries == 0
        calls.append(payload)
        return {'selected': [1]}

    monkeypatch.setattr(adapter, '_chat', summarize)
    result = adapter.summarize(transcript)
    assert result['summary'].startswith('Lecture highlights\n\n')
    assert len(calls) == 1 and len(calls[0].encode('utf-8')) <= 1800
    assert 'fact-1 ' in calls[0] and 'fact-1 ' in result['summary']
    assert result['evidence_sections'][0]['first_line_id'] == 1
    assert result['evidence_sections'][-1]['last_line_id'] == 18
    assert result['summary_citations'][-1]['line_id'] == result['evidence_sections'][-1]['first_line_id']
    assert result['summary_citations'][-1]['ts'] == f"00:{result['summary_citations'][-1]['line_id']:02}"


@pytest.mark.asyncio
async def test_local_academic_admission_prioritizes_live_captions():
    import asyncio
    from types import SimpleNamespace
    from aiohttp import web

    app = App.__new__(App)
    adapter = SimpleNamespace(provider='ollama')
    app.sessions = {'recording': {'s': SimpleNamespace(running=True)}}
    app._academic_job = None
    with pytest.raises(web.HTTPServiceUnavailable, match='captions are active'):
        await app._run_academic_job(adapter, lambda: None)
    app.sessions.clear()
    app._academic_job = asyncio.get_running_loop().create_future()
    with pytest.raises(web.HTTPServiceUnavailable, match='Another local academic'):
        await app._run_academic_job(adapter, lambda: None)
    app._academic_job.set_result(None)
    assert await app._run_academic_job(adapter, lambda: 'ready') == 'ready'


@pytest.mark.asyncio
async def test_study_cache_reopens_without_ollama_and_rejects_foreign_account(monkeypatch, tmp_path):
    from aiohttp.test_utils import TestClient, TestServer
    from accounts import db
    from backend.service import server as module

    class Adapter:
        provider, model, ready = "ollama", "qwen2.5:3b", True

        def __init__(self, config):
            pass

        def study(self, lines, mode, title):
            return {mode: [{"id": "card", "front": "Which concept?", "back": lines[0]["text"]}]}

    monkeypatch.setenv('RECORDS_DIR', str(tmp_path))
    monkeypatch.setenv('EECLASS_DB_DSN', f"sqlite:///{tmp_path / 'accounts.db'}")
    monkeypatch.setattr(module, 'DeepSeek', Adapter)
    db.reset_db_connection()
    fixture = tmp_path / 'fixture'
    fixture.mkdir()
    (fixture / 'transcript.jsonl').write_text('{"id":1,"text":"Authorized saved text"}\n', encoding='utf-8')
    payload = {'sid': 'fixture', 'mode': 'flashcards', 'lines': [{'id': 1, 'text': 'Untrusted replacement'}]}
    headers = {'X-Token': 'fixture-owner'}
    try:
        server = App()
        server.token = 'fixture-owner'
        student, _ = server.accounts.register('academic-student@example.test', 'Student', 'Passw0rd123!')
        async with TestClient(TestServer(server.build())) as client:
            response = await client.post('/api/study', json=payload, headers=headers)
            assert response.status == 200
            assert (await response.json())['flashcards'][0]['back'] == 'Authorized saved text'
        Adapter.ready = False
        restarted = App()
        restarted.token = 'fixture-owner'
        async with TestClient(TestServer(restarted.build())) as client:
            cached = await client.post('/api/study', json={**payload, 'cached_only': True}, headers=headers)
            assert cached.status == 200 and (await cached.json())['flashcards']
            foreign = await client.post('/api/study', json=payload, headers={'X-Token': student})
            assert foreign.status == 403
            (fixture / 'transcript.jsonl').write_text('{"id":1,"text":"Updated source"}\n', encoding='utf-8')
            stale = await client.post('/api/study', json={**payload, 'cached_only': True}, headers=headers)
            assert (await stale.json()) == {'flashcards': []}
    finally:
        db.reset_db_connection()


@pytest.mark.asyncio
async def test_study_progress_and_cancel_are_owner_scoped(monkeypatch, tmp_path):
    import asyncio
    import threading
    from aiohttp.test_utils import TestClient, TestServer
    from accounts import db
    from backend.service import server as module

    entered = threading.Event()

    class Adapter:
        provider, model, ready = "ollama", "qwen2.5:3b", True

        def __init__(self, config):
            pass

        def study(self, lines, mode, title, on_progress, is_cancelled):
            on_progress({"status": "running", "requested": 3, "accepted": 1})
            entered.set()
            for _ in range(100):
                if is_cancelled():
                    break
                threading.Event().wait(0.02)
            return {mode: [{"id": "partial"}], "generation": {"status": "cancelled"}}

    monkeypatch.setenv('RECORDS_DIR', str(tmp_path))
    monkeypatch.setenv('EECLASS_DB_DSN', f"sqlite:///{tmp_path / 'accounts.db'}")
    monkeypatch.setattr(module, 'DeepSeek', Adapter)
    db.reset_db_connection()
    try:
        server = App()
        server.token = 'fixture-owner'
        student, _ = server.accounts.register('progress-student@example.test', 'Student', 'Passw0rd123!')
        job_id = 'a' * 32
        headers = {'X-Token': server.token}
        path = '/api/study/jobs/' + job_id
        async with TestClient(TestServer(server.build())) as client:
            generating = asyncio.create_task(client.post('/api/study', headers=headers, json={
                'mode': 'flashcards', 'job_id': job_id, 'lines': [{'text': 'Fixture source'}]}))
            try:
                assert await asyncio.to_thread(entered.wait, 2)
                status = await client.get(path, headers=headers)
                assert (await status.json())['accepted'] == 1
                foreign = await client.delete(path, headers={'X-Token': student})
                assert foreign.status == 404
                cancelled = await client.delete(path, headers=headers)
                assert (await cancelled.json())['cancellation_requested']
                result = await generating
                assert (await result.json())['generation']['status'] == 'cancelled'
            finally:
                if not generating.done():
                    generating.cancel()
                    await asyncio.gather(generating, return_exceptions=True)
    finally:
        db.reset_db_connection()


def test_course_references_keep_distinct_session_and_line_ids():
    from backend.service.course_grounding import course_rows

    lectures = [{"sid": f"class-{index}", "lines": [{"id": 1, "ts": "00:10", "text": f"lecture {index}"}]}
                for index in range(2)]
    _, rows, references = course_rows(lectures)
    assert [row['id'] for row in rows] == [1, 2]
    assert [(entry['sid'], entry['line_id'], entry['ts']) for entry in references.values()] == [
        ('class-0', 1, '00:10'), ('class-1', 1, '00:10')]


def test_extracted_documents_and_board_stay_local(tmp_path, monkeypatch):
    import pymupdf
    import zipfile
    from backend.service.class_files import extract_text
    import board

    pdf = tmp_path / 'notes.pdf'
    with pymupdf.open() as document:
        document.new_page().insert_text((40, 40), 'Authorized PDF text')
        document.save(pdf)
    assert 'Authorized PDF text' in extract_text(str(pdf), '.pdf')
    for suffix, member in [('.docx', 'word/document.xml'), ('.pptx', 'ppt/slides/slide1.xml')]:
        path = tmp_path / f'notes{suffix}'
        with zipfile.ZipFile(path, 'w') as package:
            package.writestr(member, '<text>Authorized classroom text</text>')
        assert 'Authorized classroom text' in extract_text(str(path), suffix)
    shots = tmp_path / 'shots'
    shots.mkdir()
    (shots / 'board.png').write_bytes(b'test image')
    monkeypatch.setenv('DASHSCOPE_API_KEY', 'test-only')
    monkeypatch.setattr(board, '_qwen_describe', lambda *args: pytest.fail('Remote OCR should not run'))
    monkeypatch.setattr(board, '_rapidocr_text', lambda data: 'Local source text')
    assert 'Local source text' in board.board_content(tmp_path, {}, local_only=True)


def test_translation_does_not_pass_off_source_as_translation(monkeypatch):
    adapter = TranslationAdapter()
    monkeypatch.setattr(adapter.llm, 'chat', lambda *args, **options: 'Original text')
    with pytest.raises(ValueError, match='required response'):
        adapter.translate_text('Original text', 'en', 'hi')


@pytest.mark.asyncio
async def test_caption_connection_is_bound_to_its_account(monkeypatch, tmp_path):
    from aiohttp import WSServerHandshakeError
    from aiohttp.test_utils import TestClient, TestServer
    from accounts import db

    monkeypatch.setenv('RECORDS_DIR', str(tmp_path))
    monkeypatch.setenv('EECLASS_DB_DSN', f"sqlite:///{tmp_path / 'accounts.db'}")
    db.reset_db_connection()
    try:
        await _check_caption_connection_account(TestClient, TestServer, WSServerHandshakeError)
    finally:
        db.reset_db_connection()


async def _check_caption_connection_account(TestClient, TestServer, WSServerHandshakeError):
    server = App()
    server.token = 'local-test-owner'
    server.cfg['asr']['private_marker'] = 'not for clients'
    user_token, _ = server.accounts.register('student-fixture@example.test', 'Student', 'Passw0rd123!')
    async with TestClient(TestServer(server.build())) as client:
        async with client.ws_connect('/ws?cid=fixture', headers={'X-Token': server.token}) as websocket:
            hello = await websocket.receive_json(timeout=5)
            assert hello['type'] == 'hello'
            assert 'private_marker' not in hello['config']['asr']
            with pytest.raises(WSServerHandshakeError) as refusal:
                await client.ws_connect('/ws?cid=fixture', headers={'X-Token': user_token})
            assert refusal.value.status == 403
