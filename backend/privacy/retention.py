# -*- coding: utf-8 -*-
"""Configurable retention policies and automatic purge jobs under DPDP Act 2023.

Controls:
  - Configurable retention per data type:
      * Audio: 0 to 30 days (default 7 days; 0 = transcript only, audio discarded immediately)
      * Transcripts & Summaries: 30 to 730 days (default 365 days)
      * Processing Logs: Minimum 365 days (1 year per DPDP Rule 18 and CERT-In directions)
  - 48-hour prior deletion notification queue before automated purge.
  - Cascading file and database cleanup.
"""
import json
import os
import time

import db

DEFAULT_RETENTION_DAYS = {
    "audio": 7,              # 0 to 30 days
    "transcript": 365,       # Up to academic year
    "summary": 365,
    "processing_logs": 365,  # Statutory minimum 1 year
}

WARN_WINDOW_SECONDS = 48 * 3600  # 48 hours prior notification


def get_retention_config(cfg: dict = None) -> dict:
    """Retrieve retention thresholds from server config."""
    cfg = cfg or {}
    rc = (cfg.get("privacy") or {}).get("retention_days") or {}
    audio_days = int(rc.get("audio", DEFAULT_RETENTION_DAYS["audio"]))
    # Clamp audio retention to 0-30 days per data minimisation requirement
    audio_days = max(0, min(30, audio_days))
    return {
        "audio": audio_days,
        "transcript": max(1, int(rc.get("transcript", DEFAULT_RETENTION_DAYS["transcript"]))),
        "summary": max(1, int(rc.get("summary", DEFAULT_RETENTION_DAYS["summary"]))),
        "processing_logs": max(365, int(rc.get("processing_logs", DEFAULT_RETENTION_DAYS["processing_logs"]))),
    }


def queue_retention_warnings(records_root: str, cfg: dict = None) -> int:
    """Scan data and queue 48-hour prior notifications for data approaching deletion."""
    db.init_schema()
    ret_cfg = get_retention_config(cfg)
    now = time.time()
    audio_cutoff = now - (ret_cfg["audio"] * 86400)
    audio_warn_cutoff = audio_cutoff + WARN_WINDOW_SECONDS
    warnings_queued = 0

    if not os.path.exists(records_root):
        return 0

    with db.connection() as conn:
        with conn.cursor() as cur:
            for sid in os.listdir(records_root):
                sdir = os.path.join(records_root, sid)
                if not os.path.isdir(sdir):
                    continue
                # Get session creation time and owner
                ctime = os.path.getctime(sdir)
                owner = ""
                owner_file = os.path.join(sdir, "owner.json")
                if os.path.exists(owner_file):
                    try:
                        with open(owner_file, encoding="utf-8") as f:
                            owner = json.load(f).get("owner", "")
                    except Exception:
                        pass

                # Check if audio is within the 48-hour warning window
                if ret_cfg["audio"] > 0 and audio_cutoff < ctime <= audio_warn_cutoff:
                    scheduled_purge = ctime + (ret_cfg["audio"] * 86400)
                    cur.execute(
                        "SELECT 1 FROM retention_warnings WHERE sid = %s AND data_type = 'audio'",
                        (sid,)
                    )
                    if not cur.fetchone():
                        cur.execute(
                            "INSERT INTO retention_warnings (user_key, sid, data_type, warn_timestamp, scheduled_purge) "
                            "VALUES (%s, %s, 'audio', %s, %s)",
                            (owner or "unknown", sid, now, scheduled_purge)
                        )
                        warnings_queued += 1
    return warnings_queued


def get_pending_retention_warnings(user_key: str) -> list:
    """Retrieve active pre-deletion warning notices for a user."""
    if not user_key:
        return []
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, sid, data_type, warn_timestamp, scheduled_purge, acknowledged "
                "FROM retention_warnings WHERE user_key = %s AND acknowledged = false ORDER BY scheduled_purge ASC",
                (user_key,)
            )
            rows = cur.fetchall()
            return [{
                "id": r[0], "sid": r[1], "data_type": r[2],
                "warn_timestamp": r[3], "scheduled_purge": r[4], "acknowledged": bool(r[5])
            } for r in rows]


def run_retention_purge(records_root: str, cfg: dict = None) -> dict:
    """Execute automated purge of expired audio, transcripts, and logs."""
    db.init_schema()
    ret_cfg = get_retention_config(cfg)
    now = time.time()
    audio_cutoff = now - (ret_cfg["audio"] * 86400)
    transcript_cutoff = now - (ret_cfg["transcript"] * 86400)
    logs_cutoff = now - (ret_cfg["processing_logs"] * 86400)

    purged_audio_files = 0
    purged_sessions = 0
    purged_logs = 0

    if os.path.exists(records_root):
        for sid in list(os.listdir(records_root)):
            sdir = os.path.join(records_root, sid)
            if not os.path.isdir(sdir):
                continue
            try:
                ctime = os.path.getctime(sdir)
            except Exception:
                continue

            # 1. Purge expired audio files (keep transcripts)
            if ctime < audio_cutoff or ret_cfg["audio"] == 0:
                for fname in ("record.wav", "audio.wav", "input.pcm"):
                    fpath = os.path.join(sdir, fname)
                    if os.path.exists(fpath):
                        try:
                            os.remove(fpath)
                            purged_audio_files += 1
                        except Exception:
                            pass

            # 2. Purge entire expired session if beyond transcript retention
            if ctime < transcript_cutoff:
                try:
                    import shutil
                    shutil.rmtree(sdir, ignore_errors=True)
                    purged_sessions += 1
                    with db.connection() as conn:
                        with conn.cursor() as cur:
                            cur.execute("DELETE FROM recording_tags WHERE sid = %s", (sid,))
                            cur.execute("DELETE FROM recordings WHERE sid = %s", (sid,))
                            cur.execute("DELETE FROM retention_warnings WHERE sid = %s", (sid,))
                except Exception:
                    pass

    # 3. Purge processing logs older than statutory retention limit (>= 1 year)
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM processing_logs WHERE timestamp < %s", (logs_cutoff,))
            purged_logs = cur.rowcount

    return {
        "purged_audio_files": purged_audio_files,
        "purged_sessions": purged_sessions,
        "purged_logs": purged_logs,
        "retention_applied": ret_cfg,
    }
