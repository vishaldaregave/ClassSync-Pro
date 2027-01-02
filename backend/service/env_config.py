"""Load deployment settings from the process environment and private root .env."""

import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[1]


def _boolean(value):
    normalized = value.lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    raise ValueError("Expected true or false for a deployment setting")


def load_environment():
    load_dotenv(BACKEND_DIR.parent / ".env", override=False, interpolate=False, encoding="utf-8-sig")


def apply_environment(cfg):
    settings = (
        ("PORT", "server", "port", int),
        ("HOST", "server", "host", str),
        ("REQUIRE_TOKEN", "server", "require_token", _boolean),
        ("INVITE_CODE", "server", "invite_code", str),
        ("PUBLIC_MODE", "server", "public", _boolean),
        ("RECORDS_DIR", "server", "records_dir", lambda path: str((BACKEND_DIR / path).resolve())),
        ("ASR_MODE", "asr", "mode", str.lower),
        ("ASR_BACKEND", "asr", "backend", str.lower),
        ("ASR_MODEL", "asr", "model", str),
        ("ASR_DEVICE", "asr", "device", str.lower),
        ("ASR_CUDA_COMPUTE_TYPE", "asr", "cuda_compute_type", str.lower),
        ("ASR_CPU_THREADS", "asr", "cpu_threads", int),
        ("ASR_PREVIEW_MODE", "asr", "preview_mode", str.lower),
        ("ASR_MAX_PENDING_SEGMENTS", "asr", "max_pending_segments", int),
        ("DATA_RESIDENCY_REGION", "privacy", "data_residency_region", str.lower),
        ("ALLOW_CROSS_BORDER_TRANSFER", "privacy", "allow_cross_border", _boolean),
    )
    for env_name, section, key, convert in settings:
        value = os.environ.get(env_name)
        if value is not None and (value.strip() or env_name == "INVITE_CODE"):
            cfg.setdefault(section, {})[key] = convert(value.strip())
    return cfg
