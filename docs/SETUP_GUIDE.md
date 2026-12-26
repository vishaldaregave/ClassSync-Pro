# ClassSync Pro — Installation, Configuration & User Guide

This guide explains how to set up, configure, and use **ClassSync Pro** (Real-time Classroom Captioning and AI Notes System) from scratch. Designed for self-hosters and administrators.

---

## Table of Contents

1. [Architecture](#1-architecture)
2. [Prerequisites](#2-prerequisites)
3. [Quick Installation](#3-quick-installation)
4. [Configuration](#4-configuration)
5. [Running the Server](#5-running-the-server)
6. [Building & Deployment](#6-building--deployment)
7. [Usage Guide](#7-usage-guide)
8. [Troubleshooting & FAQ](#8-troubleshooting--faq)
9. [Security Best Practices](#9-security-best-practices)

---

## 1. Architecture

```
Web / Mobile App / Word Add-in  ──WSS/HTTPS──►  Python Backend (aiohttp, HTTPS :5901)
                                                  ├── IndicConformer / Whisper / SenseVoice (ASR)
                                                  ├── silero VAD               (Voice Activity Detection)
                                                  ├── 3D-Speaker eres2netv2    (Voiceprints)
                                                  ├── PostgreSQL / SQLite      (Accounts, sessions, metadata)
                                                  ├── records/                 (Audio WAV, transcripts, board shots)
                                                  └── Local Ollama / LLM API   (Summaries, Q&A, translation)
```

- **Backend**: Python + aiohttp handling speech recognition, voiceprints, authentication, and AI services. **Recognition and voiceprints can run 100% on CPU**; no GPU is required.
- **Frontend**: React 19 + Vite + TypeScript + Tailwind CSS in `frontend/` and `mobile/`.
- **Storage**: User accounts, sessions, and course metadata are stored in PostgreSQL or SQLite; raw audio, per-sentence transcripts, and board screenshots are stored as files in `records/`.

---

## 2. Prerequisites

| Component | Minimum Version | Description |
|---|---|---|
| Python | 3.11+ | Backend service |
| Node.js | 18+ | Frontend build |
| PostgreSQL | 14+ | Relational metadata store (or SQLite for local dev) |
| ffmpeg | Recent release | Audio transcoding |
| Disk space | ~2 GB | Offline speech models |
| Local Ollama or LLM API Key | Optional | AI summaries, flashcards, Q&A |

Supports macOS, Windows, and Linux.

---

## 3. Quick Installation

### Windows

```powershell
backend\scripts\install.ps1     # Installs Python virtual environment, dependencies, and models
backend\scripts\start.ps1       # Starts the backend service
```

### macOS / Linux

```bash
bash setup-mac.sh               # Installs dependencies and downloads models
```

---

## 4. Configuration

Copy the example configuration file:

```bash
cp backend/service/config.example.json backend/service/config.json
```

Set environment variables in `.env` (copied from `.env.example`):

```bash
export LLM_BASE_URL="http://localhost:11434/v1"
export EECLASS_DB_DSN="postgresql://user:password@localhost:5432/classsync"
```

---

## 5. Running the Server

Start the backend:

```bash
python -m backend.service.server --port 5901
```

In development mode, start the frontend dev server:

```bash
cd frontend
npm run dev
```

Open `http://localhost:3000/course`.

---

## 6. Building & Deployment

Build the desktop frontend for production:

```bash
cd frontend
BASE_PATH=/app/ npm run build
```

Production builds will be output to `frontend/out/` and served directly by the backend at `https://localhost:5901/app/course`.

---

## 7. Usage Guide

1. **Live Recording**: Click "Start Listening" to begin streaming audio capture. The system displays real-time subtitles, automatically diarizes speakers, and marks definitions and key points.
2. **Board Capture**: Use "Snap Board" during lecture to capture slides or whiteboard notes aligned with the audio timeline.
3. **AI Lecture Summaries**: After class, click "Generate Summary" to produce an overview, key takeaways, formulas, exam tips, and Q&A.
4. **Flashcards & Quizzes**: Use the Review tab to practice active recall via spaced repetition flashcards and multiple-choice quizzes.
5. **Timetable & Calendar**: Upload timetable images or PDFs to auto-populate class schedules for the semester.

---

## 8. Troubleshooting & FAQ

- **Port occupied**: Ensure no other instance is running on port 5901 (`netstat -ano | findstr :5901`).
- **Self-signed certificate warning**: Browser prompts a warning on first connection; click "Advanced" and proceed.
- **Audio input error**: Confirm microphone permissions in OS Sound Settings.

---

## 9. Security Best Practices

- Store API credentials in environment variables, never committed to git.
- Accounts feature strict multi-tenant data isolation.
- Rate limiting protects authentication and token verification routes.
