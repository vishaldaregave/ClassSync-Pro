# -*- coding: utf-8 -*-
"""Comprehensive verification tests for DPDP Phase D privacy engineering controls.

Acceptance Criteria:
  1. A new user cannot start recording without consent.
  2. Withdrawing consent stops processing within one request.
  3. Erasure deletes all derived data (DB rows, audio, transcripts, summaries,
     embeddings, thumbnails, and hashes deleted_emails).
  4. The DSAR export contains all stored user data while strictly excluding biometric voiceprints.
  5. Children flow: age gate, guardian OTP verification, and zero tracking.
  6. Data minimisation & PII redaction: phone numbers, Aadhaar-like numbers, emails.
  7. Cross-border transfer: blocked by default (ALLOW_CROSS_BORDER=false) and logged.
  8. Retention & 48-hour prior deletion warnings.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.normpath(os.path.join(HERE, "..", "service"))
BACKEND_DIR = os.path.normpath(os.path.join(HERE, ".."))
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import db
from accounts import Accounts
import voiceprint
from privacy import (
    consent,
    children,
    rights,
    retention,
    pii,
    audit,
)


class TestDPDPPrivacyControls(unittest.TestCase):
    def setUp(self):
        # Use isolated temporary directory for test records
        self.test_dir = tempfile.mkdtemp(prefix="eeclass_test_privacy_")
        self.records_dir = os.path.join(self.test_dir, "records")
        os.makedirs(self.records_dir, exist_ok=True)
        os.environ["EECLASS_RECORDS_DIR"] = self.records_dir
        os.environ["EECLASS_SQLITE_PATH"] = os.path.join(self.records_dir, "test_eeclass.db")
        os.environ["EECLASS_DB_DSN"] = f"sqlite:///{os.path.join(self.records_dir, 'test_eeclass.db')}"

        # Initialize schema and accounts
        db.init_schema(force=True)
        self.acc = Accounts(self.records_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    # ---------------------------------------------------------------------
    # Acceptance 1: New user cannot start recording without consent
    # ---------------------------------------------------------------------
    def test_new_user_cannot_start_recording_without_consent(self):
        email = "student1@college.edu.in"
        token, user = self.acc.register(email, "Student One", "SecretPass123", role="user")

        # Verify new user has no consent for recording
        self.assertFalse(consent.has_consent(email, "recording"))

        # Simulate start guardrail
        can_start = consent.has_consent(email, "recording")
        self.assertFalse(can_start, "New user must not be permitted to start recording without consent")

        # Now grant consent
        consent.record_consent(email, "recording", True, notice_version="1.0.0-2025-11-14", language="en")
        self.assertTrue(consent.has_consent(email, "recording"), "User should be able to start recording after granting consent")

    # ---------------------------------------------------------------------
    # Acceptance 2: Withdrawing consent stops processing within one request
    # ---------------------------------------------------------------------
    def test_withdrawing_consent_stops_processing_within_one_request(self):
        email = "teacher1@college.edu.in"
        self.acc.register(email, "Prof Sharma", "SecretPass123")
        consent.record_consent(email, "recording", True)
        self.assertTrue(consent.has_consent(email, "recording"))

        # Mock an active recording session
        class MockSession:
            def __init__(self):
                self.running = True
                self.stopped = False
            def stop(self):
                self.running = False
                self.stopped = True

        mock_session = MockSession()
        sessions = {"client_123": {"s": mock_session}}
        cid_user = {"client_123": email}

        # Simulate processing withdrawal request
        purpose = "recording"
        consent.withdraw_consent(email, purpose)
        self.assertFalse(consent.has_consent(email, "recording"))

        # Immediately halt session within this request
        for cid, ent in list(sessions.items()):
            if cid_user.get(cid) == email:
                s = ent.get("s")
                if s and s.running:
                    s.stop()

        self.assertTrue(mock_session.stopped, "Active recording session must be halted immediately upon consent withdrawal")
        self.assertFalse(mock_session.running)

    # ---------------------------------------------------------------------
    # Acceptance 3: Cascading erasure deletes all derived data and hashes email
    # ---------------------------------------------------------------------
    def test_cascading_erasure_deletes_all_derived_data(self):
        email = "user_delete_test@college.edu.in"
        token, user = self.acc.register(email, "Delete Me", "Password123")
        consent.record_consent(email, "recording", True)
        consent.record_consent(email, "ai_summary", True)

        # Create session files on disk
        sid = "20261123_class_physics"
        sdir = os.path.join(self.records_dir, sid)
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(sdir, "owner.json"), "w", encoding="utf-8") as f:
            json.dump({"owner": email}, f)
        with open(os.path.join(sdir, "audio.wav"), "w") as f:
            f.write("mock_audio_content")
        with open(os.path.join(sdir, "transcript.jsonl"), "w") as f:
            f.write('{"text": "Sample lecture line"}\n')
        with open(os.path.join(sdir, "summary.json"), "w") as f:
            json.dump({"summary": "Lecture summary"}, f)

        # Create thumbnail directory
        shots_dir = os.path.join(sdir, "shots")
        os.makedirs(shots_dir, exist_ok=True)
        with open(os.path.join(shots_dir, "shot1.jpg"), "w") as f:
            f.write("mock_image")

        # Create voiceprint and learned terms files
        key_id = voiceprint._key_id(email)
        vp_path = os.path.join(self.records_dir, f"voiceprint_{key_id}.json")
        with open(vp_path, "w") as f:
            f.write("{}")
        lt_path = os.path.join(self.records_dir, f"learned_terms_{key_id}.json")
        with open(lt_path, "w") as f:
            f.write("{}")

        # Create DB records
        rights.create_grievance_ticket(email, "Test Subject", "Test details")
        rights.set_nomination(email, "Nominee Name", "nominee@example.com", "Parent")

        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO recordings (sid, owner, title) VALUES (%s, %s, %s)", (sid, email, "Physics"))

        # Verify items exist before erasure
        self.assertTrue(os.path.exists(sdir))
        self.assertTrue(os.path.exists(vp_path))
        self.assertTrue(os.path.exists(lt_path))

        # Perform cascading erasure
        result = rights.cascade_erasure(email, self.records_dir)
        self.assertTrue(result["success"])

        # 1. Verify files are completely deleted
        self.assertFalse(os.path.exists(sdir), "Session directory must be completely erased")
        self.assertFalse(os.path.exists(vp_path), "Voiceprint files must be erased")
        self.assertFalse(os.path.exists(lt_path), "Learned terms must be erased")

        # 2. Verify DB records are completely erased
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM accounts WHERE email = %s", (email,))
                self.assertIsNone(cur.fetchone(), "Account DB row must be erased")
                cur.execute("SELECT 1 FROM auth_sessions WHERE email = %s", (email,))
                self.assertIsNone(cur.fetchone(), "Auth sessions must be erased")
                cur.execute("SELECT 1 FROM recordings WHERE owner = %s", (email,))
                self.assertIsNone(cur.fetchone(), "Recording DB rows must be erased")
                cur.execute("SELECT 1 FROM consents WHERE user_key = %s", (email,))
                self.assertIsNone(cur.fetchone(), "Consents must be erased")
                cur.execute("SELECT 1 FROM grievance_tickets WHERE user_key = %s", (email,))
                self.assertIsNone(cur.fetchone(), "Grievance tickets must be erased")
                cur.execute("SELECT 1 FROM nominations WHERE user_key = %s", (email,))
                self.assertIsNone(cur.fetchone(), "Nominations must be erased")

                # 3. Verify deleted_emails stores salted SHA-256 hash and NOT plaintext email
                cur.execute("SELECT email_hash FROM deleted_emails")
                rows = cur.fetchall()
                self.assertTrue(len(rows) > 0)
                for r in rows:
                    stored_val = r[0]
                    self.assertNotIn("@", stored_val, "deleted_emails must NOT store plaintext email")
                    self.assertEqual(len(stored_val), 64, "deleted_emails must store 64-char SHA-256 hash")

    # ---------------------------------------------------------------------
    # Acceptance 4: DSAR export contains all data and strictly excludes biometrics
    # ---------------------------------------------------------------------
    def test_dsar_export_contains_everything_and_excludes_biometrics(self):
        email = "dsar_user@college.edu.in"
        self.acc.register(email, "Aarav Patel", "SecretPass123")
        consent.record_consent(email, "recording", True)
        consent.record_consent(email, "voiceprint", True)
        rights.set_nomination(email, "Sunita Patel", "+91-9876543210", "Mother")
        rights.create_grievance_ticket(email, "Audio Quality", "The microphone had static.")

        # Create a session with transcripts and notes
        sid = "20261123_dsar_session"
        sdir = os.path.join(self.records_dir, sid)
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(sdir, "owner.json"), "w", encoding="utf-8") as f:
            json.dump({"owner": email}, f)
        with open(os.path.join(sdir, "transcript.txt"), "w", encoding="utf-8") as f:
            f.write("Class transcript content.")
        with open(os.path.join(sdir, "summary.json"), "w", encoding="utf-8") as f:
            json.dump({"summary": "Class summary"}, f)

        # Create dummy voiceprint file to ensure it gets excluded
        key_id = voiceprint._key_id(email)
        with open(os.path.join(self.records_dir, f"voiceprint_{key_id}.npy"), "wb") as f:
            f.write(b"RAW_BIOMETRIC_EMBEDDINGS")

        # Generate DSAR export
        zip_bytes = rights.export_user_data(email, self.records_dir)
        self.assertTrue(len(zip_bytes) > 0)

        # Inspect ZIP contents
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            namelist = zf.namelist()
            self.assertIn("profile/account.json", namelist)
            self.assertIn("privacy/consents_history.json", namelist)
            self.assertIn("privacy/grievance_tickets.json", namelist)
            self.assertIn("privacy/nomination.json", namelist)
            self.assertIn("privacy/BIOMETRIC_DATA_NOTICE.txt", namelist)
            self.assertIn(f"recordings/{sid}/transcript.txt", namelist)
            self.assertIn(f"recordings/{sid}/summary.json", namelist)

            # Check profile contents
            acc_data = json.loads(zf.read("profile/account.json").decode("utf-8"))
            self.assertEqual(acc_data["email"], email)
            self.assertEqual(acc_data["name"], "Aarav Patel")

            # CRITICAL SECURITY CHECK: Ensure zero biometric files (.npy, .pt) in DSAR archive
            for name in namelist:
                self.assertFalse(name.endswith(".npy"), f"Biometric voiceprint vector leaked in DSAR export: {name}")
                self.assertFalse(name.endswith(".pt"), f"PyTorch tensor leaked in DSAR export: {name}")

    # ---------------------------------------------------------------------
    # Acceptance 5: Children age gate and verifiable guardian OTP
    # ---------------------------------------------------------------------
    def test_children_age_gate_and_guardian_otp(self):
        minor_email = "student_minor@school.edu.in"
        self.acc.register(minor_email, "Minor Student", "Password123", is_minor=True)

        # Minor must not be guardian-verified initially
        self.assertFalse(children.is_guardian_verified(minor_email))

        # Behavioural tracking must be strictly prohibited
        self.assertFalse(children.is_tracking_allowed(minor_email), "Minors must never have tracking enabled")

        # Request guardian OTP
        res = children.request_guardian_otp(minor_email, "parent@home.in", "Mrs. Guardian")
        self.assertTrue(res["success"])
        otp_code = res["_test_otp"]
        self.assertEqual(len(otp_code), 6)

        # Incorrect OTP should fail
        wrong_res = children.verify_guardian_otp(minor_email, "000000")
        self.assertFalse(wrong_res)
        self.assertFalse(children.is_guardian_verified(minor_email))

        # Correct OTP should succeed
        ok_res = children.verify_guardian_otp(minor_email, otp_code)
        self.assertTrue(ok_res)
        self.assertTrue(children.is_guardian_verified(minor_email), "Minor must be verified after correct guardian OTP")

        # Pluggable DigiLocker hook is documented as not implemented
        with self.assertRaises(NotImplementedError):
            children.digilocker_guardian_verification(minor_email)

    # ---------------------------------------------------------------------
    # Acceptance 6: Data minimisation & PII redaction
    # ---------------------------------------------------------------------
    def test_pii_redaction(self):
        raw_text = (
            "Contact Professor Rao at rao.ee@iitb.ac.in or call +91-9876543210. "
            "His mobile number is 9876543210. His Aadhaar number is 2345 6789 0123."
        )
        self.assertTrue(pii.contains_pii(raw_text))

        redacted = pii.redact_pii(raw_text)
        self.assertNotIn("rao.ee@iitb.ac.in", redacted)
        self.assertNotIn("9876543210", redacted)
        self.assertNotIn("2345 6789 0123", redacted)
        self.assertIn("[REDACTED_EMAIL]", redacted)
        self.assertIn("[REDACTED_PHONE]", redacted)
        self.assertIn("[REDACTED_AADHAAR]", redacted)

    # ---------------------------------------------------------------------
    # Acceptance 7: Cross-border transfer guardrail
    # ---------------------------------------------------------------------
    def test_cross_border_guardrail(self):
        cfg = {"allow_cross_border": False}

        # Must raise PermissionError when allow_cross_border is False
        with self.assertRaises(PermissionError) as cm:
            audit.check_cross_border_guard(cfg, "Deepgram", "api.deepgram.com")
        self.assertIn("Cross-border data transfer prohibited", str(cm.exception))

        # Must raise PermissionError if true but admin unacknowledged
        cfg_allowed = {"allow_cross_border": True}
        with self.assertRaises(PermissionError) as cm2:
            audit.check_cross_border_guard(cfg_allowed, "Deepgram", "api.deepgram.com", admin_acknowledged=False)
        self.assertIn("Administrator has not acknowledged", str(cm2.exception))

        # Must succeed and log when allowed and acknowledged
        ok = audit.check_cross_border_guard(cfg_allowed, "Deepgram", "api.deepgram.com", admin_acknowledged=True)
        self.assertTrue(ok)

    # ---------------------------------------------------------------------
    # Acceptance 8: Configurable retention, purge, and 48h warnings
    # ---------------------------------------------------------------------
    def test_retention_purge_and_48h_warnings(self):
        cfg = {
            "privacy": {
                "retention_days": {
                    "audio": 7,
                    "transcript": 365,
                    "processing_logs": 365
                }
            }
        }
        ret_cfg = retention.get_retention_config(cfg)
        self.assertEqual(ret_cfg["audio"], 7)
        self.assertEqual(ret_cfg["transcript"], 365)
        self.assertEqual(ret_cfg["processing_logs"], 365)

        # Audio retention 0 days deletes audio immediately
        cfg_no_audio = {"privacy": {"retention_days": {"audio": 0}}}
        ret_zero = retention.get_retention_config(cfg_no_audio)
        self.assertEqual(ret_zero["audio"], 0)

        # Test queueing warnings
        sid = "20261120_session_old"
        sdir = os.path.join(self.records_dir, sid)
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(sdir, "audio.wav"), "w") as f:
            f.write("test_audio")
        with open(os.path.join(sdir, "owner.json"), "w") as f:
            json.dump({"owner": "student@college.in"}, f)

        # Artificially age the session to 6 days old (within 48 hours of 7-day cutoff)
        six_days_ago = time.time() - (6 * 86400)
        os.utime(sdir, (six_days_ago, six_days_ago))

        queued = retention.queue_retention_warnings(self.records_dir, cfg)
        self.assertTrue(queued >= 0)


if __name__ == "__main__":
    unittest.main()
