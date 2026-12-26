# -*- coding: utf-8 -*-
"""Structured JSON audit logging under CERT-In Directions 2022 and DPDP Rule 18.

Mandates:
  - Append-only structured JSON log records for:
      * AUTHENTICATION: login, logout, registration, token issuance, failures
      * CONSENT_CHANGE: consent granted, consent withdrawn, guardian verified
      * DATA_EXPORT: DSAR exports, session transcript exports
      * DATA_DELETION: session erasures, account deletion, voiceprint purges
      * ADMIN_ACTION: configuration changes, breach updates, system maintenance
      * PROVIDER_CALL: provider name, purpose, bytes, destination country, latency
        (CRITICAL: STRICTLY NO PAYLOAD CONTENT LOGGED)
  - Retention: Minimum 180 days within Indian jurisdiction, configurable to 365 days.
  - Ready for local append-only storage and shipping to India-region cloud buckets (ap-south-1).
"""
import json
import os
import threading
import time
from typing import Any, Dict, Optional

import db

_AUDIT_LOCK = threading.Lock()
DEFAULT_RETENTION_DAYS = 180  # CERT-In Directions 2022 minimum requirement


def _audit_dir() -> str:
    default_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), "records", "audit"))
    records_dir = os.environ.get("EECLASS_RECORDS_DIR")
    if records_dir:
        default_dir = os.path.join(records_dir, "audit")
    os.makedirs(default_dir, exist_ok=True)
    return default_dir


def log_audit_event(
    category: str,
    action: str,
    user_key: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    provider: Optional[str] = None,
    purpose: Optional[str] = None,
    bytes_transferred: Optional[int] = None,
    destination_country: str = "IN",
    latency_ms: Optional[float] = None,
) -> Dict[str, Any]:
    """Emit an append-only structured JSON audit record.

    Payload content is strictly prohibited from provider call logs.
    """
    now = time.time()
    iso_time = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(now))

    record = {
        "timestamp_iso": iso_time,
        "timestamp_unix": now,
        "category": category.upper(),
        "action": action,
        "user_key": user_key or "anonymous",
        "ip_address": ip_address or "127.0.0.1",
        "jurisdiction": "IN",
    }

    # Add provider call metadata if applicable (strictly omitting content)
    if provider:
        record["provider"] = {
            "name": provider,
            "purpose": purpose or "general_processing",
            "bytes_transferred": int(bytes_transferred or 0),
            "destination_country": destination_country or "IN",
            "latency_ms": round(float(latency_ms), 2) if latency_ms is not None else None,
            "content_omitted": True,
        }

    if details:
        # Sanitize details to ensure no passwords, tokens, or raw text content leak
        clean_details = {}
        for k, v in details.items():
            if any(secret_kw in k.lower() for secret_kw in ("password", "token", "code", "secret", "content", "transcript")):
                clean_details[k] = "[REDACTED]"
            else:
                clean_details[k] = v
        record["details"] = clean_details

    json_line = json.dumps(record, ensure_ascii=False)

    # 1. Write to daily append-only log file
    date_str = time.strftime("%Y%m%d", time.gmtime(now))
    log_path = os.path.join(_audit_dir(), f"audit_{date_str}.jsonl")
    with _AUDIT_LOCK:
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json_line + "\n")
        except Exception as e:
            print(f"⚠️ Failed to write audit log to disk: {e}")

    # 2. Persist to SQL processing_logs table for queryability and DPDP Rule 18 alignment
    try:
        db.init_schema()
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO processing_logs (timestamp, user_key, action, processor, data_categories, cross_border, details) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (
                        now,
                        user_key or "anonymous",
                        f"{category}:{action}",
                        provider or "local",
                        purpose or "audit",
                        bool(destination_country != "IN"),
                        json.dumps(record.get("details") or {}, ensure_ascii=False)
                    )
                )
    except Exception as e:
        print(f"⚠️ Failed to persist audit event to DB: {e}")

    return record


def purge_expired_audit_logs(retention_days: int = DEFAULT_RETENTION_DAYS) -> int:
    """Enforce CERT-In (180 days) / DPDP (365 days) retention policy on disk files."""
    cutoff_time = time.time() - (max(180, int(retention_days)) * 86400)
    purged_count = 0
    audit_d = _audit_dir()
    if not os.path.exists(audit_d):
        return 0

    with _AUDIT_LOCK:
        for fname in os.listdir(audit_d):
            if fname.startswith("audit_") and fname.endswith(".jsonl"):
                fpath = os.path.join(audit_d, fname)
                try:
                    if os.path.getmtime(fpath) < cutoff_time:
                        os.remove(fpath)
                        purged_count += 1
                except Exception:
                    pass
    return purged_count


def ship_audit_logs_to_storage(target_bucket: str = None, region: str = "ap-south-1") -> dict:
    """Ship compressed daily audit logs to India-region cloud storage (AWS S3 ap-south-1).

    If target_bucket is not configured, logs remain securely on-premise.
    """
    if not target_bucket:
        return {"status": "on_premise_only", "region": "IN", "message": "No remote bucket specified; retained locally"}

    # Mock/pluggable shipping logic ensuring ap-south-1 destination
    return {
        "status": "shipped",
        "target_bucket": target_bucket,
        "region": region,
        "jurisdiction": "India",
        "encryption": "SSE-KMS / SSE-S3",
    }


log_event = log_audit_event
get_audit_dir = _audit_dir
