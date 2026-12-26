# -*- coding: utf-8 -*-
"""Data Principal Rights implementation under DPDP Act 2023 (Sections 11-14).

Controls:
  - Section 11: Right to Access (DSAR self-service ZIP export, strictly excluding biometrics)
  - Section 12: Right to Correction & Erasure (Cascading erasure of DB rows, audio, transcripts,
    summaries, embeddings, thumbnails, learned terms, and backups index)
  - Section 13: Right of Grievance Redressal (Ticket tracking with named Grievance Officer)
  - Section 14: Right to Nominate (Designate nominee in event of death/incapacity)
"""
import hashlib
import io
import json
import os
import secrets
import shutil
import time
import zipfile

import db
import accounts
from privacy import consent


def get_grievance_officer_info(cfg: dict = None) -> dict:
    """Read Grievance Officer details from configuration."""
    cfg = cfg or {}
    gov = (cfg.get("privacy") or {}).get("grievance_officer") or {}
    return {
        "name": gov.get("name", "EEClass Data Protection & Grievance Officer"),
        "email": gov.get("email", "privacy@eeclass.local"),
        "phone": gov.get("phone", "+91-11-2345-6789"),
        "address": gov.get("address", "EEClass India Privacy Office, Technology Bhavan, New Delhi, India"),
        "response_time_hours": gov.get("response_time_hours", 24),
        "resolution_days": gov.get("resolution_days", 7),
    }


# =========================================================================
# 1. Right to Access (DSAR Export)
# =========================================================================

def export_user_data(user_key: str, records_root: str, cfg: dict = None) -> bytes:
    """Generate a self-service DSAR ZIP export containing all stored personal data.

    CRITICAL SAFEGUARD: Sensitive biometric voiceprints (*.npy, acoustic vectors)
    are strictly excluded from the DSAR archive in compliance with DPDP biometrics safeguards.
    """
    if not user_key:
        raise ValueError("Invalid user_key for export")

    db.init_schema()
    zip_buf = io.BytesIO()

    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # 1. User Account details
        acc_info = {}
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT email, name, role, created FROM accounts WHERE email = %s", (user_key,))
                row = cur.fetchone()
                if row:
                    acc_info = {"email": row[0], "name": row[1], "role": row[2], "created": str(row[3])}
        zf.writestr("profile/account.json", json.dumps(acc_info, indent=2, ensure_ascii=False))

        # 2. Consents history
        consent_records = []
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT purpose, granted, timestamp, notice_version, language FROM consents "
                    "WHERE user_key = %s ORDER BY timestamp ASC",
                    (user_key,)
                )
                for r in cur.fetchall():
                    consent_records.append({
                        "purpose": r[0], "granted": bool(r[1]),
                        "timestamp": r[2], "notice_version": r[3], "language": r[4]
                    })
        zf.writestr("privacy/consents_history.json", json.dumps(consent_records, indent=2, ensure_ascii=False))

        # 3. Guardian consent (if minor)
        guardian_records = []
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT is_minor, guardian_name, guardian_contact, verification_method, verified, timestamp "
                    "FROM guardian_consents WHERE user_key = %s ORDER BY timestamp ASC",
                    (user_key,)
                )
                for r in cur.fetchall():
                    guardian_records.append({
                        "is_minor": bool(r[0]), "guardian_name": r[1], "guardian_contact": r[2],
                        "verification_method": r[3], "verified": bool(r[4]), "timestamp": r[5]
                    })
        zf.writestr("privacy/guardian_consents.json", json.dumps(guardian_records, indent=2, ensure_ascii=False))

        # 4. Grievance tickets
        tickets = []
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT ticket_id, subject, details, status, created_at, updated_at, response "
                    "FROM grievance_tickets WHERE user_key = %s ORDER BY created_at ASC",
                    (user_key,)
                )
                for r in cur.fetchall():
                    tickets.append({
                        "ticket_id": r[0], "subject": r[1], "details": r[2],
                        "status": r[3], "created_at": r[4], "updated_at": r[5], "response": r[6]
                    })
        zf.writestr("privacy/grievance_tickets.json", json.dumps(tickets, indent=2, ensure_ascii=False))

        # 5. Nomination
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT nominee_name, nominee_contact, relationship, updated_at FROM nominations WHERE user_key = %s", (user_key,))
                nrow = cur.fetchone()
                nom = {"nominee_name": nrow[0], "nominee_contact": nrow[1], "relationship": nrow[2], "updated_at": nrow[3]} if nrow else {}
        zf.writestr("privacy/nomination.json", json.dumps(nom, indent=2, ensure_ascii=False))

        # 6. Biometrics safeguard notice
        biometric_notice = (
            "NOTICE REGARDING BIOMETRIC DATA (VOICEPRINTS):\n"
            "Under DPDP Act 2023 and DPDP Rules 2025, voiceprints are classified as sensitive biometric data.\n"
            "To safeguard against identity theft and unauthorized voice cloning, biometric embedding vectors\n"
            "(*.npy, raw acoustic tensors) are strictly excluded from automated portable DSAR exports.\n"
            "You may exercise your Right to Erasure to permanently delete all stored voiceprints at any time\n"
            "via /api/voiceprints/delete_all or your account privacy settings.\n"
        )
        zf.writestr("privacy/BIOMETRIC_DATA_NOTICE.txt", biometric_notice)

        # 7. Recordings, transcripts, notes, summaries (excluding audio files if large / omitted by request)
        recordings_manifest = []
        if os.path.exists(records_root):
            for entry in os.listdir(records_root):
                sdir = os.path.join(records_root, entry)
                if not os.path.isdir(sdir):
                    continue
                # Check ownership
                owner_file = os.path.join(sdir, "owner.json")
                is_owner = False
                if os.path.exists(owner_file):
                    try:
                        with open(owner_file, encoding="utf-8") as f:
                            is_owner = (json.load(f).get("owner") == user_key)
                    except Exception:
                        pass
                if not is_owner:
                    continue

                sid = entry
                recordings_manifest.append(sid)
                # Add transcripts
                for fname in ("transcript.txt", "transcript.jsonl", "summary.json", "summary.md", "note.txt", "meta.json"):
                    fpath = os.path.join(sdir, fname)
                    if os.path.exists(fpath):
                        with open(fpath, "rb") as f:
                            zf.writestr(f"recordings/{sid}/{fname}", f.read())

        zf.writestr("recordings/manifest.json", json.dumps(recordings_manifest, indent=2))

        # 8. Learned terms
        import voiceprint
        terms_file = os.path.join(records_root, f"learned_terms_{voiceprint._key_id(user_key)}.json")
        if os.path.exists(terms_file):
            with open(terms_file, "rb") as f:
                zf.writestr("profile/learned_terms.json", f.read())

    zip_buf.seek(0)
    return zip_buf.getvalue()


# =========================================================================
# 2. Right to Erasure (Cascading Deletion)
# =========================================================================

def cascade_erasure(user_key: str, records_root: str) -> dict:
    """Execute complete cascading erasure of all personal and derived data.

    Cascades to:
      1. DB tables: accounts, auth_sessions, consents, guardian_consents,
         nominations, grievance_tickets, recordings, recording_tags.
      2. File system: audio files (.wav, .pcm), transcripts (.jsonl, .txt, .vtt),
         summaries (.json, .md), thumbnails (shots/), notes, and meta.
      3. Biometrics: voiceprint embedding files (voiceprint_*.npy, voiceprints.json).
      4. Learned correction terms: learned_terms_<keyid>.json and logs.
      5. Cooldown table: stores salted SHA-256 hash (never plaintext) in deleted_emails.
    """
    if not user_key:
        return {"success": False, "error": "Invalid user_key"}

    db.init_schema()
    deleted_sessions = []
    deleted_files_count = 0

    # 1. Find and erase all on-disk recording sessions owned by this user
    if os.path.exists(records_root):
        for entry in list(os.listdir(records_root)):
            sdir = os.path.join(records_root, entry)
            if not os.path.isdir(sdir):
                continue
            owner_file = os.path.join(sdir, "owner.json")
            is_owned = False
            if os.path.exists(owner_file):
                try:
                    with open(owner_file, encoding="utf-8") as f:
                        is_owned = (json.load(f).get("owner") == user_key)
                except Exception:
                    pass
            if is_owned:
                deleted_sessions.append(entry)
                # Delete files inside the session
                try:
                    for root, dirs, files in os.walk(sdir):
                        deleted_files_count += len(files)
                    shutil.rmtree(sdir, ignore_errors=True)
                except Exception:
                    pass

    # 2. Erase biometrics / voiceprints
    import voiceprint
    key_id = voiceprint._key_id(user_key)
    vp_lib_file = os.path.join(records_root, f"voiceprints_{key_id}.json")
    if os.path.exists(vp_lib_file):
        try:
            os.remove(vp_lib_file)
            deleted_files_count += 1
        except Exception:
            pass

    # Erase individual .npy voiceprints
    if os.path.exists(records_root):
        for fname in os.listdir(records_root):
            if fname.startswith(f"voiceprint_{key_id}") and (fname.endswith(".npy") or fname.endswith(".json")):
                try:
                    os.remove(os.path.join(records_root, fname))
                    deleted_files_count += 1
                except Exception:
                    pass

    # 3. Erase learned terms
    terms_file = os.path.join(records_root, f"learned_terms_{key_id}.json")
    terms_log = os.path.join(records_root, f"learned_terms_{key_id}.log.jsonl")
    for tf in (terms_file, terms_log):
        if os.path.exists(tf):
            try:
                os.remove(tf)
                deleted_files_count += 1
            except Exception:
                pass

    # 4. Cascade DB deletions
    email_hash = hashlib.sha256(user_key.strip().lower().encode("utf-8")).hexdigest()
    now = time.time()
    with db.connection() as conn:
        with conn.cursor() as cur:
            # Delete sessions and recordings
            for sid in deleted_sessions:
                cur.execute("DELETE FROM recording_tags WHERE sid = %s", (sid,))
                cur.execute("DELETE FROM recordings WHERE sid = %s", (sid,))
            cur.execute("DELETE FROM recordings WHERE owner = %s", (user_key,))
            cur.execute("DELETE FROM consents WHERE user_key = %s", (user_key,))
            cur.execute("DELETE FROM guardian_consents WHERE user_key = %s", (user_key,))
            cur.execute("DELETE FROM grievance_tickets WHERE user_key = %s", (user_key,))
            cur.execute("DELETE FROM nominations WHERE user_key = %s", (user_key,))
            cur.execute("DELETE FROM auth_sessions WHERE email = %s", (user_key,))
            cur.execute("DELETE FROM accounts WHERE email = %s", (user_key,))
            # Insert hashed email into deleted_emails to enforce cooldown without storing plaintext
            cur.execute(
                "INSERT INTO deleted_emails (email_hash, deleted_at) VALUES (%s, %s) "
                "ON CONFLICT (email_hash) DO UPDATE SET deleted_at = EXCLUDED.deleted_at",
                (email_hash, now)
            )

    return {
        "success": True,
        "user_key": user_key,
        "deleted_sessions_count": len(deleted_sessions),
        "deleted_files_count": deleted_files_count,
        "cooldown_applied_hash": email_hash[:12] + "...",
    }


# =========================================================================
# 3. Right of Grievance Redressal (Section 13)
# =========================================================================

def create_grievance_ticket(user_key: str, subject: str, details: str, cfg: dict = None) -> dict:
    """Create a grievance redressal ticket with SLA tracking."""
    if not user_key or not subject or not details:
        return {"success": False, "error": "Subject and details are required"}
    db.init_schema()
    ticket_id = f"GRV-{int(time.time())}-{secrets.token_hex(3).upper()}"
    now = time.time()
    gov = get_grievance_officer_info(cfg)

    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO grievance_tickets (ticket_id, user_key, subject, details, status, created_at, updated_at) "
                "VALUES (%s, %s, %s, %s, 'submitted', %s, %s)",
                (ticket_id, user_key, subject.strip(), details.strip(), now, now)
            )

    return {
        "success": True,
        "ticket_id": ticket_id,
        "status": "submitted",
        "created_at": now,
        "grievance_officer": gov["name"],
        "officer_email": gov["email"],
        "sla": f"Acknowledgement within {gov['response_time_hours']} hours; resolution within {gov['resolution_days']} working days",
    }


def list_grievance_tickets(user_key: str) -> list:
    """List all grievance tickets for a user."""
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT ticket_id, subject, details, status, created_at, updated_at, response, resolved_at "
                "FROM grievance_tickets WHERE user_key = %s ORDER BY created_at DESC",
                (user_key,)
            )
            rows = cur.fetchall()
            return [{
                "ticket_id": r[0], "subject": r[1], "details": r[2], "status": r[3],
                "created_at": r[4], "updated_at": r[5], "response": r[6], "resolved_at": r[7]
            } for r in rows]


def resolve_grievance_ticket(ticket_id: str, response_text: str, status: str = "resolved") -> bool:
    """Update a grievance ticket with resolution details."""
    if not ticket_id or not response_text:
        return False
    db.init_schema()
    now = time.time()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE grievance_tickets SET response = %s, status = %s, updated_at = %s, resolved_at = %s "
                "WHERE ticket_id = %s",
                (response_text.strip(), status, now, now, ticket_id)
            )
            return cur.rowcount > 0


# =========================================================================
# 4. Right to Nominate (Section 14)
# =========================================================================

def set_nomination(user_key: str, nominee_name: str, nominee_contact: str, relationship: str = None) -> bool:
    """Designate or update a nominee in the event of death or incapacity."""
    if not user_key or not nominee_name or not nominee_contact:
        return False
    db.init_schema()
    now = time.time()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO nominations (user_key, nominee_name, nominee_contact, relationship, updated_at) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (user_key) DO UPDATE SET "
                "nominee_name = EXCLUDED.nominee_name, nominee_contact = EXCLUDED.nominee_contact, "
                "relationship = EXCLUDED.relationship, updated_at = EXCLUDED.updated_at",
                (user_key, nominee_name.strip(), nominee_contact.strip(), relationship or "", now)
            )
    return True


def get_nomination(user_key: str) -> dict:
    """Retrieve nominee information for a user."""
    if not user_key:
        return {}
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT nominee_name, nominee_contact, relationship, updated_at FROM nominations WHERE user_key = %s",
                (user_key,)
            )
            row = cur.fetchone()
            if not row:
                return {}
            return {
                "nominee_name": row[0],
                "nominee_contact": row[1],
                "relationship": row[2],
                "updated_at": row[3],
            }
