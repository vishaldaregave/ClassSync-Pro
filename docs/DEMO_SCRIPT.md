# 5-Minute Evaluator & Institutional Demo Script

This script provides an exact 5-minute step-by-step walkthrough of EEClass India for evaluators, institutional administrators, and faculty. It demonstrates multilingual ASR, Hinglish code-switching, AI summaries, regional Marathi translation, DPDP consent flows, data erasure, and CERT-In 180-day structured audit logs.

---

## 0. Demo Setup & Credentials
- **Local Application URL**: `https://localhost` (or `http://localhost:5901`)
- **Seeded Demo Account**:
  - **Email**: `demo_prof@iitb.ac.in`
  - **Password**: `DemoIndia2026!`
  - **Role**: `teacher`
- **Seeding Command**:
  ```bash
  python scripts/seed_demo.py
  ```

---

## 1. Minute-by-Minute Walkthrough

### [00:00 – 01:00] Authentication & Multilingual DPDP Consent Flow
1. **Login**:
   - Open `https://localhost` in the browser.
   - Enter `demo_prof@iitb.ac.in` and `DemoIndia2026!`.
   - *Highlight*: Authentication is protected by Argon2id cryptographic hashing with automatic session tracking (`auth_sessions`).
2. **Itemised Privacy Notice (DPDP Rule 3)**:
   - Click the **Privacy & Consent** shield icon in the top header (or settings).
   - Show the multilingual notice available in **English, Hindi, and Marathi**.
   - Review the granular itemised purposes:
     - [x] Lecture Audio Recording
     - [ ] Biometric Voiceprints *(Demonstrate that it is OFF by default)*
     - [x] AI Summarization & Flashcards
     - [x] Translation between Indian Languages
     - [x] Sovereign Cloud Processing (India Region)
   - *Key takeaway*: Emphasize that consent is purpose-specific, versioned (`1.0.0-2025-11-14`), and stored with timestamp and client IP.

---

### [01:00 – 02:00] Live Multilingual ASR & Spoken Greek Math Symbols
1. **Open Session 1**: `[DEMO] EE201: Continuous-Time Fourier Transform`.
2. **Review Real-Time Captions**:
   - Play the audio segment or observe the transcription timeline.
   - *Spoken Words*: *"The forward transform X of omega is defined as the integral of x of t e to the power minus j omega t dt, where omega is 2 pi f."*
   - *Rendered Output*: Notice how spoken Greek letter names ("omega", "pi") automatically format as mathematical KaTeX symbols:
     $$X(\omega) = \int_{-\infty}^{\infty} x(t) e^{-j\omega t} dt, \quad \omega = 2\pi f$$
   - *Highlight*: Common words like "pie" or "new" are context-aware and preserved as regular words unless surrounded by mathematical operators or variables.

---

### [02:00 – 03:00] Hindi / Hinglish Code-Switching & Weighted Emphasis
1. **Open Session 2**: `[DEMO] EE202: Bipolar Junction Transistors (BJT)`.
2. **Hinglish Code-Switching**:
   - Show segment 2: *"यह याद रखिए कि कलेक्टर करंट आईसी इक्वल्स बीटा टाइम्स आईबी प्लस आईसीईओ।"*
   - Show segment 3: *"Common emitter configuration mein current gain beta is related to common base gain alpha by beta equals alpha upon 1 minus alpha."*
   - Rendered transcript:
     $$I_C = \beta I_B + I_{CEO}, \quad \beta = \frac{\alpha}{1 - \alpha}$$
3. **Weighted Emphasis Rule Triggers**:
   - Click on the green highlight chip on Segment 2 and Segment 3.
   - Point out the scored criteria:
     - Strong verbal cue: `strong_cue:याद रखिए` (+2)
     - Real definition: `definition:related to` (+2)
     - Exam deadline: `deadline:mid-term` (+1)
   - *Key takeaway*: Mere announcements ("the definition of X") are rejected by the anti-announcement guard until the actual mathematical or conceptual definition is delivered.

---

### [03:00 – 04:00] AI Lecture Summaries & Marathi Translation
1. **Structured Academic Summary**:
   - Click on the **AI Summary** tab for EE202.
   - Walk through the auto-generated sections:
     - **Executive Takeaway**: Operational physics of BJT transistors.
     - **Curriculum Glossary**: Definitions of BJT, $\alpha$, and $\beta$.
     - **Action Items**: Tutorial notebook derivation exercises.
     - **Self-Test Flashcards / Revision Questions**: Standard exam questions with hidden answers.
2. **On-Demand Regional Translation (Marathi)**:
   - Click the language translation toggle and select **Marathi (मराठी)**.
   - Show instantaneous rendering of the summary and glossary:
     > *"या व्याख्यानात कॉमन एमिटर (CE) आणि कॉमन बेस (CB) कॉन्फिगरेशनमधील बायपोलर जंक्शन ट्रान्झिस्टर (BJT) चे कार्य आणि गणितीय संबंध स्पष्ट केले गेले आहेत."*
   - *Key takeaway*: Supports all 22 Eighth Schedule Indian languages without cloud egress to foreign AI providers.

---

### [04:00 – 05:00] Data Principal Rights & CERT-In 180-Day Audit Logging
1. **Self-Service DSAR Export (Section 11)**:
   - Navigate to Account Settings $\rightarrow$ Privacy Rights.
   - Click **Export My Data (DSAR)**.
   - Inspect the downloaded ZIP archive: contains profile, consent audit history, transcripts, notes, and AI summaries, while strictly excluding sensitive biometric voiceprint vectors.
2. **Right to Erasure (Section 12)**:
   - Demonstrate the **Delete All My Data** flow.
   - Point out that erasure triggers an immediate cascading purge: database records, session directories, audio chunks, and summaries are permanently erased, while the user's email is converted to a salted SHA-256 hash for cooldown enforcement.
3. **Structured Audit Log Inspection (CERT-In 180-Day WORM)**:
   - Open terminal or admin console and view the latest JSONL audit log:
     ```bash
     cat records/audit/audit_$(date +%Y%m%d).jsonl
     ```
   - Show real entries:
     ```json
     {"timestamp": "2026-11-23T04:04:24.102Z", "event_type": "authentication", "email": "demo_prof@iitb.ac.in", "auth_method": "argon2id", "status": "success"}
     {"timestamp": "2026-11-23T04:04:24.103Z", "event_type": "consent_grant", "user_key": "demo_prof@iitb.ac.in", "purposes": ["recording", "ai_summary", "translation", "third_party"], "notice_version": "1.0.0-2025-11-14"}
     {"timestamp": "2026-11-23T04:04:24.104Z", "event_type": "provider_call", "provider": "indicconformer", "purpose": "asr_transcription", "bytes_sent": 1048576, "dest_country": "IN"}
     ```
   - *Key takeaway*: **Zero speech, text, or prompt payloads appear in audit logs**, fulfilling CERT-In log retention without creating secondary data leak vectors.
