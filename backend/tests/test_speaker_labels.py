import os
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.normpath(os.path.join(HERE, ".."))
SERVICE_DIR = os.path.normpath(os.path.join(BACKEND_DIR, "service"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from service.server import Session


def _session(*, enabled, names=None, matched_name=None):
    session = Session.__new__(Session)
    session.names = names or {}
    session.spk = SimpleNamespace(
        enabled=enabled,
        match_name=lambda _sid: matched_name,
    )
    return session


def test_disabled_identification_does_not_guess_teacher_or_student_role():
    session = _session(enabled=False)
    assert session.caption_speaker_name(0, 0.0) == "Unknown speaker"
    assert session.caption_speaker_name(1, 0.0) == "Unknown speaker"


def test_missing_embedding_is_unknown_but_manual_name_is_preserved():
    session = _session(enabled=True, names={1: "Consenting volunteer"})
    assert session.caption_speaker_name(0, 0.0) == "Unknown speaker"
    assert session.caption_speaker_name(1, 0.0) == "Consenting volunteer"


def test_identified_labels_retain_enrolled_or_role_labels():
    session = _session(enabled=True, matched_name="Enrolled speaker")
    assert session.caption_speaker_name(1, 0.7) == "Enrolled speaker"
    session = _session(enabled=True)
    assert session.caption_speaker_name(0, 1.0) == "Instructor"
