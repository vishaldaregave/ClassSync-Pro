import os
from pathlib import Path
from unittest.mock import patch

from backend.llm.client import LLMClient
from backend.service import db, env_config, mailer, oss_store


def test_root_env_overlays_config_without_overriding_process(tmp_path, monkeypatch):
    monkeypatch.setattr(env_config, "BACKEND_DIR", tmp_path / "backend")
    (tmp_path / ".env").write_text(
        'PORT=5901\nRECORDS_DIR=records\nINVITE_CODE=\nREQUIRE_TOKEN=true\nPUBLIC_MODE=false\n'
        'DATA_RESIDENCY_REGION=in\nALLOW_CROSS_BORDER_TRANSFER=false\nASR_MODE=auto\nASR_BACKEND=indicconformer\n'
        'ASR_MODEL=D:/Models/Whisper-Turbo\n'
        'SMTP_FROM_NAME="Classroom Captions"\n',
        encoding="utf-8",
    )
    with patch.dict(os.environ, {"PORT": "5910"}, clear=True):
        env_config.load_environment()
        cfg = env_config.apply_environment({"server": {"invite_code": "old"}, "asr": {"backend": "whisper"}})
        assert cfg["server"]["port"] == 5910
        assert cfg["server"]["invite_code"] == ""
        assert cfg["server"]["require_token"] is True
        assert cfg["server"]["public"] is False
        assert Path(cfg["server"]["records_dir"]) == tmp_path / "backend" / "records"
        assert cfg["asr"]["backend"] == "indicconformer"
        assert cfg["asr"]["mode"] == "auto"
        assert cfg["asr"]["model"] == "D:/Models/Whisper-Turbo"
        assert cfg["privacy"] == {"data_residency_region": "in", "allow_cross_border": False}
        assert mailer._cfg()["name"] == "Classroom Captions"


def test_gemini_is_blocked_before_creating_network_request():
    with patch.dict(os.environ, {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "test-only"}, clear=True):
        client = LLMClient({"privacy": {"allow_cross_border": False}})
        assert not client.ready
        with patch("urllib.request.build_opener") as build_opener:
            try:
                client.chat("Instructions", "test")
            except PermissionError as error:
                assert "cross-border" in str(error)
            else:
                raise AssertionError("Remote LLM call was not blocked")
            build_opener.assert_not_called()


def test_gemini_uses_its_endpoint_only_when_allowed():
    with patch.dict(os.environ, {"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "test-only"}, clear=True):
        client = LLMClient({"privacy": {"allow_cross_border": True}})
        assert client.ready
        assert client.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
        assert client.model == "gemini-2.5-flash"
        assert client.api_key == "test-only"


def test_unconfigured_supabase_keeps_disk_and_sqlite():
    with patch.dict(os.environ, {"STORAGE_BACKEND": "supabase", "ALLOW_CROSS_BORDER_TRANSFER": "false"}, clear=True):
        assert not oss_store.enabled()
        assert db._dsn() == "sqlite:///eeclass.db"
