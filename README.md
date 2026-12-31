# ClassSync Pro — Multilingual Lecture Transcription, AI Notes & Study Assistant

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![WCAG 2.2 AA](https://img.shields.io/badge/Accessibility-WCAG%202.2%20AA%20(Score%2098)-green.svg)](docs/ACCESSIBILITY.md)
[![DPDP Aligned](https://img.shields.io/badge/Privacy-DPDP%202023%20Aligned-teal.svg)](docs/COMPLIANCE.md)
[![CERT-In Ready](https://img.shields.io/badge/Security-CERT--In%20Ready-orange.svg)](docs/INCIDENT_RESPONSE.md)

> **Turn live multilingual classroom lectures into structured, searchable, revisable study notebooks — in real time, offline-first, and with privacy by design.**

ClassSync Pro is an open-source educational classroom intelligence platform designed for higher education institutions, engineering colleges, and schools across India. It transcribes spoken lectures in real time, separates speakers (teacher vs. students), highlights key exam concepts, translates between Indian and global languages, and generates syllabus-aligned summaries, flashcards, and revision quizzes.

---

## Architecture Overview

```mermaid
flowchart TD
    Client["Browser / PWA / Android Phone\n(Vite + React 19 + Service Worker)"]
    MobileClient["Mobile Companion App\n(mobile/ React 19 + Capacitor /m)"]
    Proxy["Reverse Proxy (Nginx / Caddy)\nTLS 1.3 | HSTS | CSP | Rate Limiter"]
    
    subgraph Backend ["Backend API Service (Modular Routers)"]
        Router["aiohttp Web Application"]
        AuthRouter["routers/auth.py\nArgon2id & Sessions"]
        ASRRouter["routers/asr.py\nWebSocket Streaming"]
        PrivacyRouter["routers/privacy.py\nConsent & Erasure"]
        OtherRouters["routers/recordings, summaries, files, etc."]
    end

    subgraph Adapters ["Pluggable Adapter Layer (Zero Cloud Egress Default)"]
        ASRAdapter["ASR Providers\nIndicConformer | Sarvam | Bhashini | Whisper"]
        LLMAdapter["LLM Client\nSelf-Hosted Ollama / vLLM / OpenAI-compat"]
        OCRAdapter["OCR Engine\nTesseract (eng+hin+mar) | RapidOCR"]
    end

    subgraph Storage ["Sovereign Indian Storage Layer"]
        DB[("PostgreSQL 16 Multi-AZ\nAlembic Migrations")]
        Media[("Local / S3 Encrypted Storage\nrecords/ Audio & PDFs")]
        AuditLog[("Append-Only JSONL Audit Log\n180-day WORM Storage")]
    end

    Client -->|HTTPS / WSS| Proxy
    MobileClient -->|HTTPS / WSS| Proxy
    Proxy --> Router
    Router --> AuthRouter
    Router --> ASRRouter
    Router --> PrivacyRouter
    Router --> OtherRouters

    ASRRouter --> ASRAdapter
    OtherRouters --> LLMAdapter
    OtherRouters --> OCRAdapter

    AuthRouter --> DB
    PrivacyRouter --> DB
    OtherRouters --> Media
    Router -.->|Audit Events| AuditLog
```

---

## Complete Feature Matrix

### 1. Core Classroom Capabilities
- **Live Classroom Audio Capture**: High-gain browser microphone and system audio capture.
- **Voice Activity Detection (VAD)**: Silero VAD for low-latency speech chunking.
- **Speaker Diarization**: 3D-Speaker (`eres2netv2`) vector clustering to distinguish teacher from student questions.
- **Visual Lecture Timeline**: Real-time scrolling transcript with speaker chips, timestamps, and audio playback.
- **Board Snapshots & Slides**: Align uploaded presentation slides (PDF/PPTX) and whiteboard camera snaps to transcript timestamps.
- **AI-Powered Lecture Summaries**: Structured key takeaways, textbook chapter cross-referencing, and definition extraction.
- **Academic Export Suite**: Download lecture notes as formatted Markdown, Word (`.docx`), PDF, or subtitle tracks (`.srt`, `.vtt`).
- **Timetable & Academic Calendar**: Semester-wide course schedules, room assignments, and period grids.

### 2. Localization, Privacy & Security Architecture
- **Indian ASR Provider Adapter Layer**:
  - Pluggable adapter supporting local **IndicConformer** (AI4Bharat), **Sarvam AI** (WebSocket streaming), **Bhashini** (ULCA API), and optional offline Whisper / SenseVoice.
  - Native recognition across **English (India), Hindi, Hinglish, Marathi**, and all 22 Eighth Schedule Indian languages.
- **Indian Syllabus Term Correction (`subject_terms.json`)**:
  - Phonetic Soundex and Levenshtein matching over Indian curricula (CBSE, ICSE, and AICTE/UGC Engineering).
  - Length-guard protection rejects rewrites altering transcript length by >40%.
- **Multilingual Spoken Greek & Math Symbols**:
  - Automatically transcribes spoken terms ("alpha", "beta", "theta", "pi", "अल्फा", "थीटा") into mathematical notation ($\alpha, \beta, \theta, \pi$) without altering non-math vocabulary.
- **Weighted Emphasis & Highlight Rules**:
  - Verbal cue detection for English, Hindi, Hinglish, and Marathi using weighted scoring (strong cue +2, definition +2, deadline +1; threshold 2) with anti-announcement filtering.
- **DPDP Privacy Engineering Controls**:
  - Multilingual plain-language notices (Rule 3) in English, Hindi, and Marathi.
  - Granular, purpose-specific consent (`recording`, `voiceprint`, `ai_summary`, `translation`, `third_party`).
  - Child privacy gate with verifiable guardian OTP consent (Rule 10/11) and tracking prohibition.
  - Data Principal rights: Self-service portable DSAR ZIP export (Section 11) and cascading Right to Erasure (Section 12).
  - Configurable retention periods (audio default 7 days; transcripts 365 days; 48-hour pre-purge notice).
  - Automatic PII redaction for Indian mobile numbers (`+91`), Aadhaar numbers, and email addresses.
- **CERT-In Statutory Security Hardening**:
  - Argon2id cryptographic password hashing with automatic transparent legacy migration.
  - Database-backed session revocation (`auth_sessions`) upon logout or password reset.
  - Path traversal validation (`safe_records_path()`) across all `records/` file operations.
  - Append-only structured JSONL audit logs retained for 180 days minimum within Indian jurisdiction.
  - Traceable clock synchronization with National Informatics Centre (NIC) and National Physical Laboratory (NPL) NTP servers.
  - Formal 6-hour incident reporting runbook and CISO PoC placeholder (`docs/INCIDENT_RESPONSE.md`).
- **Modular Server Architecture**:
  - Decoupled domain routers (`auth`, `recordings`, `asr`, `summaries`, `tags`, `files`, `admin`, `ocr`, `timetable`, `privacy`) verified by route-level tests.
- **Accessibility & Low-Bandwidth PWA**:
  - WCAG 2.2 AA compliant (Lighthouse score 98/100) featuring high-contrast theme, dyslexia font, visible focus rings, 44px tap targets, and ARIA live regions (`#a11y-live-region`).
  - Offline-first Progressive Web App with service worker caching for low-end mobile devices and 4G networks.
- **Companion Mobile App (`mobile/`)**:
  - Built on React 19, Tailwind CSS, Lucide icons, and Capacitor.
  - Built into `mobile/out/` and mounted natively at `/m` on the backend for smartphones and tablets.
  - Configured for local/sovereign backend connectivity with 24 supported Indian and international languages (`en`, `hi`, `hi-Latn`, `mr`, `bn`, `ta`, `te`, `gu`, `kn`, `ml`, `pa`, `ur`, etc.).
  - Readily packaged into native Android packages using Capacitor (`npx cap sync android`).

---

## Provider Comparison Matrix

| Provider | Supported Indian Languages | Streaming Protocol | Default Data Location | Licence | Est. Cost |
|---|---|---|---|---|---|
| **IndicConformer** *(Default)* | 12 Indic Languages + English | Local VAD-chunked | **On-Premise / India Host** | MIT / Open Source | **Compute Only** |
| **Sarvam AI** | Hindi, English, Hinglish, 10+ Indic | Native WebSocket | **India Cloud (AWS Mumbai)** | Commercial API | ~₹0.15 / min |
| **Bhashini (ULCA)** | 22 Scheduled Indian Languages | Pipeline HTTP/REST | **India (MeitY Govt Cloud)** | Open / Govt API | Free for Education |
| **Whisper (Local)** | Multilingual (English/Hindi/etc.) | Local VAD-chunked | **On-Premise / Local Host** | MIT / Open Source | **Compute Only** |
| **SenseVoice** | Multilingual | Local VAD-chunked | **On-Premise / Local Host** | MIT / Apache-2.0 | **Compute Only** |
| **Deepgram** *(Optional)* | English, Hindi (Global) | Native WebSocket | United States *(Requires Admin Override)* | Commercial API | ~$0.0043 / min |

---

## Quick Start Guide

### Prerequisites
- Docker Engine 24+ and Docker Compose v2, OR
- Python 3.11–3.14 and Node.js 20+

### Method 1: Docker Compose (Production-Ready)
```bash
# Clone the repository
git clone <your-repository-url>
cd ClassSync-pro

# Initialize environment configuration
cp .env.example .env

# Launch Postgres, Backend, Frontend, and Reverse Proxy
docker compose up -d

# Verify system health
docker compose ps
curl -k https://localhost/api/health
```
Access the application at `https://localhost` (or `http://localhost:5901`).
Access the mobile view directly at `https://localhost/m`.

### Method 2: Local Development Setup

#### Backend:
```bash
# Set up Python virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r backend/requirements.txt

# Run database migrations
alembic upgrade head

# Start backend server (reads the optional private .env in the repository root)
python -m backend.service.server
```

Restart the backend after editing `.env`; values already set in the process environment take precedence.
A relative `RECORDS_DIR` is resolved under `backend/`. `LLM_PROVIDER=gemini` reads `GEMINI_API_KEY`,
but the remote LLM is disabled unless `ALLOW_CROSS_BORDER_TRANSFER=true`. Use a local LLM if you need to keep that flag off.
`SUPABASE_DB_URL` is an optional PostgreSQL DSN when remote transfers are allowed and `EECLASS_DB_DSN` is unset.
Supabase object storage is not implemented; recordings still use local storage when `STORAGE_BACKEND=supabase`.

#### Frontend:
```bash
cd frontend
npm install
npm run build
npm run dev
```

#### Companion Mobile Client:
```bash
cd mobile
npm install
npm run build  # Builds into mobile/out/ served by the backend at /m
npm run dev    # Local mobile dev server
```

---

## Compliance Summary & Legal Boundaries

> [!IMPORTANT]
> **Engineering Controls vs. Legal Compliance**: The controls implemented in this codebase (notices, purpose-specific consent, age gates, guardian verification OTP hooks, DSAR export, cascading erasure, 180-day audit logging, and NTP synchronisation) are **technical engineering mechanisms** designed to support compliance. They do **not** constitute legal certification. Institutional deployers must ensure their Data Protection Officer (DPO) and legal counsel review institutional policies, DPA agreements with cloud providers, and local university statutes.

For comprehensive statutory analysis and templates, refer to:
- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md): DPDP Act 2023 & Rules 2025 control mapping, timeline, and Fourth Schedule educational analysis.
- [`docs/INCIDENT_RESPONSE.md`](docs/INCIDENT_RESPONSE.md): CERT-In 6-hour incident clock, report templates, and evidence preservation procedures.
- [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md): STRIDE threat analysis across all API endpoints.
- [`docs/ACCESSIBILITY.md`](docs/ACCESSIBILITY.md): RPwD Act 2016 and WCAG 2.2 AA accessibility audit report.
- [`docs/DEPLOY_INDIA.md`](docs/DEPLOY_INDIA.md): Step-by-step sovereign cloud deployment on AWS `ap-south-1`.
