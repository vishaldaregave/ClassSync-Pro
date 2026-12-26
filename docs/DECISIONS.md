# Architecture & Statutory Decisions Log (docs/DECISIONS.md)

This document records architectural, statutory, and standards-alignment decisions made for ClassSync Pro, including statutory source references for CERT-In Directions and DPDP Act/Rules.

---

## Decision Log

### 1. CERT-In Directions 2022 Reference & Statutory Obligations
- **Date**: 2026-11-23
- **Statutory Source**: Directions under sub-section (6) of section 70B of the Information Technology Act, 2000 relating to information security practices, procedure, prevention, response and reporting of cyber incidents for Safe & Trusted Internet.
- **Reference Number**: Direction No. 20(3)/2022-CERT-In dated **28 April 2022** (published at `https://www.cert-in.org.in/PDF/CERT-In_Directions_70B_28.04.2022.pdf`).
- **Key Mandates Implemented**:
  1. **6-Hour Mandatory Cyber Incident Reporting**: All service providers, intermediaries, data centres, bodies corporate must report listed cyber incidents to CERT-In within 6 hours of noticing them. Point of contact: `incident@cert-in.org.in`, Phone: `+91-1800-11-4949`.
  2. **180-Day ICT System Log Retention**: Maintenance of system logs for a period of 180 days within Indian jurisdiction. ClassSync Pro implements structured JSON audit logging with a default retention of 180 days, configurable up to 365 days (to harmonize with DPDP Rule 18).
  3. **Mandatory NTP Clock Synchronization**: All ICT systems must synchronise their system clocks to the Network Time Protocol (NTP) servers of the National Informatics Centre (NIC) or National Physical Laboratory (NPL), or servers traceable to them. Configured servers: `samay1.nic.in`, `samay2.nic.in`, `time.nplindia.org`.
  4. **Designated Point of Contact (PoC)**: Formal declaration of PoC interface for CERT-In communication.

### 2. Password Hashing: Argon2id with PBKDF2 Backward Compatibility
- **Date**: 2026-11-23
- **Context**: OWASP Password Storage Cheat Sheet recommends Argon2id as the primary algorithm for password hashing (v=19, m=65536, t=3, p=4).
- **Decision**: Upgrade password hashing from PBKDF2-HMAC-SHA256 (600k iters) to **Argon2id**. Existing PBKDF2 hashes continue to verify seamlessly and transparently re-hash to Argon2id on next successful authentication.

### 3. Server Modularisation: Router/Service Architecture
- **Date**: 2026-11-23
- **Context**: The legacy `server.py` had grown to ~4,000 lines, mixing WebSocket handling, HTTP routing, database access, and domain logic.
- **Decision**: Split `server.py` into modular routers in `backend/routers/` without changing any route contract, parameter name, or HTTP status code:
  - `auth`: `/api/register`, `/api/login`, `/api/me`, `/api/logout`, `/api/account/delete`
  - `recordings`: `/api/sessions`, `/api/transcript/{sid}`, `/api/audio/{sid}`, `/api/shot/{sid}`
  - `asr`: `/api/asr/providers`, `/api/asr/languages`, `/api/asr/active`
  - `summaries`: `/api/summarize`, `/api/course/summary`, `/api/study`, `/api/ask`
  - `tags`: `/api/tags`, `/api/sessions/{sid}/tags`
  - `files`: `/api/meeting/files`, `/api/class/files/{id}`
  - `admin`: `/api/settings`, `/health`, administrative endpoints
  - `ocr`: `/api/syllabus/upload`, `/api/shot/{sid}`
  - `timetable`: `/api/timetable/*`, `/api/schedule`, `/api/syllabus/*`
  - `privacy`: `/api/privacy/*`, `/api/voiceprints/*`
  Route-level regression tests (`backend/tests/test_all_routes.py`) run before and after router extraction to guarantee 100% contract preservation.

### 4. Reverse Proxy Hardening: Caddy / Nginx & Production TLS
- **Date**: 2026-11-23
- **Context**: Legacy setup used self-signed Python-native HTTPS on port 5901.
- **Decision**: Terminate TLS at a battle-tested reverse proxy (Nginx / Caddy) on port 443/80, forwarding to `localhost:5901` over loopback. Enforce HSTS (Strict-Transport-Security: max-age=63072000; includeSubDomains; preload), Content Security Policy (CSP), X-Content-Type-Options: nosniff, X-Frame-Options: SAMEORIGIN, and secure SameSite cookies.

### 5. Web Accessibility: WCAG 2.2 Level AA & RPwD Act 2016
- **Date**: 2026-11-23
- **Context**: Rights of Persons with Disabilities (RPwD) Act 2016 and Guidelines for Indian Government Websites (GIGW) mandate accessible digital systems.
- **Decision**: Enforce WCAG 2.2 AA target:
  - Visible focus indicators on all interactive elements.
  - 44px minimum tap target sizes for mobile and touch devices.
  - High contrast and dark themes.
  - Atkinson Hyperlegible / OpenDyslexic font options for neurodivergent and low-vision learners.
  - Live ARIA regions (`aria-live="polite"`) for real-time speech captions.
  - Automated CI accessibility assertions via axe-core / Lighthouse.

### 6. Progressive Web App (PWA) & Offline Resiliency
- **Date**: 2026-11-23
- **Context**: Students and faculty across Indian tier-2/tier-3 colleges and rural institutions often experience intermittent 4G/3G connectivity.
- **Decision**: Implement a standards-compliant Web App Manifest (`manifest.webmanifest`) and Cache-First Service Worker (`sw.js`) enabling offline lecture review, cached transcripts, and installable PWA experience on Android and desktop devices.
