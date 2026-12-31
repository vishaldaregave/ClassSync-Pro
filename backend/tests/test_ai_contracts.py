import json

import pytest

from backend.service.server import App, DeepSeek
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
    assert spans[0] == {'start': 0, 'end': 12, 'text': 'Cache memory', 'reason': 'course_term'}
    assert any(span['reason'] == 'definition' for span in spans)
    assert all(text[span['start']:span['end']] == span['text'] for span in spans)


def test_term_correction_uses_course_vocabulary():
    fixer = TermFixer(['Cache memory'], include_builtin=False)
    assert fixer.fix('CPU cash memory') == ('CPU cash memory', 'CPU Cache memory', [('cash memory', 'Cache memory')])
    assert fixer.fix('Cash memory') == ('Cash memory', 'Cash memory', [])
    assert fixer.fix('My sequel') == ('My sequel', 'My sequel', [])


def test_llm_study_checks_answer_indexes_and_citations(monkeypatch):
    adapter = DeepSeek()
    example = {'id': 2, 'ts': '00:12', 'start': 12, 'text': 'A cache stores recently used values.'}
    question = {'question': 'What does a cache store?', 'options': ['Recent values', 'A', 'B', 'C'],
                'answer': 0, 'why': 'The lecture says so.', 'ts': '00:12'}
    monkeypatch.setattr(adapter, '_chat', lambda *args: {'quiz': [{**question, 'answer': 4}, question]})
    assert adapter.study([example], 'quiz') == {'quiz': [{**question, 'start': 12}]}
    monkeypatch.setattr(adapter, '_chat', lambda *args: {'answer': 'Recent values', 'cite_ids': [9, 2, 2]})
    assert adapter.ask([example], 'What does it store?')['cites'] == [
        {'line_id': 2, 'ts': '00:12', 'start': 12, 'text': example['text']}]


def test_translation_does_not_pass_off_source_as_translation(monkeypatch):
    adapter = TranslationAdapter()
    monkeypatch.setattr(adapter.llm, 'chat', lambda *args, **options: 'Original text')
    with pytest.raises(ValueError, match='distinct translation'):
        adapter.translate_text('Original text', 'en', 'hi')


@pytest.mark.asyncio
async def test_caption_connection_is_bound_to_its_account(monkeypatch, tmp_path):
    from aiohttp import WSServerHandshakeError
    from aiohttp.test_utils import TestClient, TestServer

    monkeypatch.setenv('RECORDS_DIR', str(tmp_path))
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
