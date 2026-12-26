#!/usr/bin/env python3
"""
scripts/seed_demo.py
Seeds a realistic, synthetic demo dataset for EEClass India.
Clearly labelled as SYNTHETIC DEMO DATA for evaluation and demonstration.
"""

import json
import os
import sys
import time
from datetime import datetime

# Add project root and backend/service to sys.path
root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
service_dir = os.path.join(root_dir, "backend", "service")
sys.path.insert(0, root_dir)
sys.path.insert(0, service_dir)

from backend.service.accounts import _hash_pw
from backend.service.audit_logger import log_audit_event, get_audit_dir
import backend.service.db as db

def seed_demo():
    print("=" * 60)
    print("Seeding EEClass India Demo Dataset (Synthetic / Clearly Labelled)")
    print("=" * 60)

    # Initialize DB schema
    db.init_schema()

    # Create Demo Accounts
    demo_email = "demo_prof@iitb.ac.in"
    demo_name = "Dr. Rajesh Sharma"
    demo_pass = "DemoIndia2026!"
    argon_hash = _hash_pw(demo_pass)

    with db.connection() as conn:
        with conn.cursor() as cur:
            # Clear previous demo entries if any
            cur.execute("DELETE FROM accounts WHERE email = %s", (demo_email,))
            cur.execute("DELETE FROM recordings WHERE owner = %s", (demo_email,))
            cur.execute("DELETE FROM consents WHERE user_key = %s", (demo_email,))

            # Insert Demo User
            cur.execute("""
                INSERT INTO accounts (email, name, role, pw)
                VALUES (%s, %s, 'teacher', %s)
            """, (demo_email, demo_name, argon_hash))

            # Insert Demo Tags
            cur.execute("INSERT OR IGNORE INTO tags (id, label, color) VALUES (901, %s, '#2563eb')", ('EE201: Signals & Systems',))
            cur.execute("INSERT OR IGNORE INTO tags (id, label, color) VALUES (902, %s, '#059669')", ('EE202: Analog Electronics',))

            # Insert Consent Audit Records
            now_ts = time.time()
            purposes = ["recording", "ai_summary", "translation", "third_party"]
            for p in purposes:
                cur.execute("""
                    INSERT INTO consents (user_key, purpose, granted, timestamp, notice_version, language, ip_address)
                    VALUES (%s, %s, 1, %s, '1.0.0-2025-11-14', 'en', '127.0.0.1')
                """, (demo_email, p, now_ts))

            # Insert Recordings
            cur.execute("""
                INSERT OR REPLACE INTO recordings (sid, title, owner, duration_s, course_id, has_summary)
                VALUES ('session_ee201_demo', %s, %s, 35.0, 'EE201', 0)
            """, ('[DEMO] EE201: Continuous-Time Fourier Transform', demo_email))
            cur.execute("INSERT OR IGNORE INTO recording_tags (sid, tag_id) VALUES ('session_ee201_demo', 901)")

            cur.execute("""
                INSERT OR REPLACE INTO recordings (sid, title, owner, duration_s, course_id, has_summary)
                VALUES ('session_ee202_demo', %s, %s, 29.0, 'EE202', 1)
            """, ('[DEMO] EE202: Bipolar Junction Transistors (BJT)', demo_email))
            cur.execute("INSERT OR IGNORE INTO recording_tags (sid, tag_id) VALUES ('session_ee202_demo', 902)")

    # Create Demo Storage Filesystem
    records_dir = os.path.abspath("records")
    session_1_dir = os.path.join(records_dir, "session_ee201_demo")
    session_2_dir = os.path.join(records_dir, "session_ee202_demo")
    os.makedirs(session_1_dir, exist_ok=True)
    os.makedirs(session_2_dir, exist_ok=True)

    # Session 1: Signals & Systems (English + Greek symbols + Emphasis)
    session_1_meta = {
        "id": "session_ee201_demo",
        "title": "[DEMO] EE201: Continuous-Time Fourier Transform",
        "instructor": "Dr. Rajesh Sharma",
        "institution": "IIT Bombay / AICTE Curriculum",
        "is_synthetic_demo": True,
        "language": "en-IN",
        "created_at": time.time() - 86400 * 2,
    }
    with open(os.path.join(session_1_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(session_1_meta, f, indent=2)

    session_1_transcript = [
        {
            "id": "seg_1",
            "start": 0.0,
            "end": 6.5,
            "speaker": "Dr. Rajesh Sharma",
            "raw_text": "Good morning class. Today we will derive the continuous-time Fourier transform.",
            "text": "Good morning class. Today we will derive the continuous-time Fourier transform.",
            "highlight": False,
        },
        {
            "id": "seg_2",
            "start": 7.0,
            "end": 16.2,
            "speaker": "Dr. Rajesh Sharma",
            "raw_text": "Note this down carefully, this fundamental equation will appear in your mid-term examination.",
            "text": "Note this down carefully, this fundamental equation will appear in your mid-term examination.",
            "highlight": True,
            "highlight_reasons": ["strong_cue:note this down", "deadline:mid-term"],
        },
        {
            "id": "seg_3",
            "start": 17.0,
            "end": 28.5,
            "speaker": "Dr. Rajesh Sharma",
            "raw_text": "The forward transform X of omega is defined as the integral of x of t e to the power minus j omega t dt, where omega is 2 pi f.",
            "text": "The forward transform $X(\\omega)$ is defined as the integral of $x(t) e^{-j\\omega t} dt$, where $\\omega = 2\\pi f$.",
            "highlight": True,
            "highlight_reasons": ["definition:defined as"],
        },
        {
            "id": "seg_4",
            "start": 29.0,
            "end": 35.0,
            "speaker": "Student Question",
            "raw_text": "Sir, does the Dirichlet condition apply here for convergence?",
            "text": "Sir, does the Dirichlet condition apply here for convergence?",
            "highlight": False,
        },
    ]
    with open(os.path.join(session_1_dir, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump(session_1_transcript, f, indent=2)

    # Session 2: Analog Electronics (Hindi / Hinglish Code-Switching + Marathi Translation)
    session_2_meta = {
        "id": "session_ee202_demo",
        "title": "[DEMO] EE202: Bipolar Junction Transistors (BJT)",
        "instructor": "Dr. Rajesh Sharma",
        "institution": "IIT Bombay / AICTE Curriculum",
        "is_synthetic_demo": True,
        "language": "hi-IN",
        "created_at": time.time() - 86400 * 1,
    }
    with open(os.path.join(session_2_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(session_2_meta, f, indent=2)

    session_2_transcript = [
        {
            "id": "seg_21",
            "start": 0.0,
            "end": 8.0,
            "speaker": "Dr. Rajesh Sharma",
            "raw_text": "अब हम बाइपोलर जंक्शन ट्रांजिस्टर के वर्किंग प्रिंसिपल्स को समझेंगे।",
            "text": "अब हम बाइपोलर जंक्शन ट्रांजिस्टर के वर्किंग प्रिंसिपल्स को समझेंगे।",
            "highlight": False,
        },
        {
            "id": "seg_22",
            "start": 8.5,
            "end": 18.0,
            "speaker": "Dr. Rajesh Sharma",
            "raw_text": "यह याद रखिए कि कलेक्टर करंट आईसी इक्वल्स बीटा टाइम्स आईबी प्लस आईसीईओ।",
            "text": "यह याद रखिए कि कलेक्टर करंट $I_C = \\beta I_B + I_{CEO}$।",
            "highlight": True,
            "highlight_reasons": ["strong_cue:याद रखिए"],
        },
        {
            "id": "seg_23",
            "start": 19.0,
            "end": 29.0,
            "speaker": "Dr. Rajesh Sharma",
            "raw_text": "Common emitter configuration mein current gain beta is related to common base gain alpha by beta equals alpha upon 1 minus alpha.",
            "text": "Common emitter configuration mein current gain $\\beta$ is related to common base gain $\\alpha$ by $\\beta = \\frac{\\alpha}{1 - \\alpha}$.",
            "highlight": True,
            "highlight_reasons": ["definition:related to"],
        },
    ]
    with open(os.path.join(session_2_dir, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump(session_2_transcript, f, indent=2)

    # Session 2 AI Summary + Marathi Translation
    session_2_summary = {
        "summary": "This lecture introduced the operational physics and mathematical relationships of Bipolar Junction Transistors (BJT) in Common Emitter (CE) and Common Base (CB) configurations. Key current equations and current gain parameters were derived.",
        "glossary": [
            {"term": "BJT", "definition": "Bipolar Junction Transistor — a current-controlled semiconductor device."},
            {"term": "Beta ($\\beta$)", "definition": "Common-emitter current gain, representing collector current over base current ($I_C / I_B$)."},
            {"term": "Alpha ($\\alpha$)", "definition": "Common-base current gain, representing collector current over emitter current ($I_C / I_E$)."}
        ],
        "action_items": [
            "Derive $\\beta = \\frac{\\alpha}{1 - \\alpha}$ in your engineering tutorial notebook.",
            "Review Early effect and base-width modulation before the next laboratory session."
        ],
        "revision_questions": [
            "What is the mathematical relationship between common-base gain $\\alpha$ and common-emitter gain $\\beta$?",
            "Why is the Common Emitter configuration most widely preferred for voltage and power amplification?"
        ],
        "translations": {
            "mr": {
                "summary": "या व्याख्यानात कॉमन एमिटर (CE) आणि कॉमन बेस (CB) कॉन्फिगरेशनमधील बायपोलर जंक्शन ट्रान्झिस्टर (BJT) चे कार्य आणि गणितीय संबंध स्पष्ट केले गेले आहेत.",
                "glossary": [
                    {"term": "BJT", "definition": "बायपोलर जंक्शन ट्रान्झिस्टर — विद्युत प्रवाह नियंत्रित सेमीकंडक्टर डिव्हाइस."},
                    {"term": "बीटा ($\\beta$)", "definition": "कॉमन-एमिटर करंट गेन, बेस करंटवरील कलेक्टर करंटचे प्रमाण ($I_C / I_B$)."},
                    {"term": "अल्फा ($\\alpha$)", "definition": "कॉमन-बेस करंट गेन, एमिटर करंटवरील कलेक्टर करंटचे प्रमाण ($I_C / I_E$)."}
                ]
            }
        }
    }
    with open(os.path.join(session_2_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(session_2_summary, f, indent=2)

    # Seed Structured Audit Log Events (CERT-In 180-Day Format)
    log_audit_event("authentication", {
        "email": demo_email,
        "auth_method": "argon2id",
        "status": "success",
        "client_ip": "127.0.0.1"
    })

    log_audit_event("consent_grant", {
        "user_key": demo_email,
        "purposes": purposes,
        "notice_version": "1.0.0-2025-11-14",
        "language": "en",
        "client_ip": "127.0.0.1"
    })

    log_audit_event("provider_call", {
        "user_key": demo_email,
        "provider": "indicconformer",
        "purpose": "asr_transcription",
        "bytes_sent": 1048576,
        "bytes_received": 1420,
        "dest_country": "IN",
        "model": "indicconformer-hi"
    })

    log_audit_event("data_export", {
        "user_key": demo_email,
        "export_type": "dsar_zip",
        "records_count": 2,
        "status": "completed"
    })

    log_audit_event("deletion", {
        "user_key": demo_email,
        "action": "simulated_erasure_test",
        "entities_purged": ["sessions", "consents", "learned_terms"],
        "status": "verified"
    })

    print(f"\n[PASS] Successfully seeded synthetic demo dataset:")
    print(f"  Account:    {demo_email} (Password: {demo_pass})")
    print(f"  Session 1:  EE201 Signals & Systems (English + Greek math + Weighted highlights)")
    print(f"  Session 2:  EE202 Analog Electronics (Hindi/Hinglish + Summary + Marathi translation)")
    print(f"  Consents:   4 DPDP granular purposes recorded with version 1.0.0-2025-11-14")
    print(f"  Audit Logs: Seeded structured JSONL events in {get_audit_dir()}")
    print("=" * 60)

if __name__ == "__main__":
    seed_demo()
