# Comprehensive Threat Model & Route Security Matrix

> [!IMPORTANT]
> **Statutory Alignment**: DPDP Act 2023 (Section 8(5) - Reasonable Security Safeguards) & CERT-In Cyber Security Directions 2022.
> This document provides an exhaustive threat analysis of all HTTP endpoints and WebSocket interfaces in EEClass India using the **STRIDE** methodology (Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege).

---

## 1. System Architecture & Trust Boundaries

```
[Untrusted Public Internet / Campus Network]
                    │
                    ▼
[Reverse Proxy: Nginx / Caddy (Port 443)] ── TLS 1.3 / HSTS / CSP / Rate Limiting / Cert-In Access Log
                    │ Loopback / Private Network
                    ▼
[Aiohttp Application Server (Port 5901)]
    ├── SecurityHeadersMiddleware (CSP, X-Frame-Options, CSRF / Origin Validation)
    ├── Auth Guard & Role Verification (_check_token, _is_admin, _is_super)
    ├── Data Isolation Guard (_owns_session, safe_records_path)
    │
    ├── [Routers / Handlers]
    │      ├── auth.py
    │      ├── recordings.py
    │      ├── asr.py
    │      ├── summaries.py
    │      ├── tags.py
    │      ├── files.py
    │      ├── admin.py
    │      ├── ocr.py
    │      ├── timetable.py
    │      └── privacy.py
    │
    └── [Data & Storage Layer]
           ├── SQL Database (PostgreSQL / SQLite: accounts, auth_sessions, consents, logs)
           ├── Local Storage (records/: audio, transcripts, summaries, embeddings)
           └── Structured Audit Logs (records/audit/*.jsonl, 180-365 day retention)
```

---

## 2. Exhaustive Route-by-Route Security & Threat Matrix

| # | Method | Route Path | Service / Router | Auth Required? | Required Role | Rate Limit | Threats (STRIDE) & Mitigations Applied | Status |
|---|---|---|---|---|---|---|---|---|
| **1** | `GET` | `/health` | `admin` | No | Public | None | **I, D**: System reconnaissance / DoS. Returns minimal health status without leaking stack traces or internal topology. | Hardened |
| **2** | `POST` | `/api/register/code` | `auth` | No | Public | 8/hour per IP | **S, D**: Email bombing / resource exhaustion. Throttled per IP, 60s cooldown per address. | Hardened |
| **3** | `POST` | `/api/register` | `auth` | No | Public | 5/min per IP | **S, E**: Brute force verification / role spoofing. Forces role to 'user', verifies single-use OTP, Argon2id hashing, minor age gate. | Hardened |
| **4** | `POST` | `/api/login` | `auth` | No | Public | 5/min per IP | **S, B**: Credential stuffing / brute force. Argon2id verification, failed attempt audit logging, high-entropy 256-bit token issued. | Hardened |
| **5** | `GET` | `/api/me` | `auth` | Yes | Authenticated | 60/min | **I**: Identity disclosure. Verifies active unexpired session token, returns sanitized user profile. | Hardened |
| **6** | `POST` | `/api/logout` | `auth` | Yes | Authenticated | 60/min | **R**: Session lingering. Immediately deletes token from `auth_sessions`. | Hardened |
| **7** | `POST` | `/api/account/delete` | `auth` | Yes | Authenticated | 5/min | **T, E**: Malicious deletion. Re-requires password, cascades complete erasure across disk and DB, writes SHA-256 hash to `deleted_emails`. | Hardened |
| **8** | `GET` | `/ws` | `asr` | Yes | Authenticated | 10 conns | **S, T, D**: Unauthorized live eavesdropping / socket DoS. Token required, consent checked before start, max_sessions capped. | Hardened |
| **9** | `GET` | `/ws_meeting` | `asr` | Yes | Authenticated | 10 conns | **S, D**: Meeting translation hijacking. Token validated, isolated session slot. | Hardened |
| **10** | `GET` | `/api/asr/providers` | `asr` | No | Public | 60/min | **I**: Capability enumeration. Exposes available models without sensitive host credentials. | Hardened |
| **11** | `GET` | `/api/asr/languages` | `asr` | No | Public | 60/min | **I**: Language capability list. Read-only static capabilities. | Hardened |
| **12** | `GET` | `/api/asr/active` | `asr` | No | Public | 60/min | **I**: Active provider name. Read-only status. | Hardened |
| **13** | `GET` | `/api/sessions` | `recordings` | Yes | Authenticated | 60/min | **I**: Multi-tenant data leakage. Filtered strictly to caller's owned sessions (`owner = user_key`). | Hardened |
| **14** | `GET` | `/api/transcript/{sid}` | `recordings` | Yes | Authenticated | 120/min | **I, T**: Cross-tenant transcript read / directory traversal. Ownership verified via `_owns_session`, path validated via `safe_records_path`. | Hardened |
| **15** | `POST` | `/api/transcript/{sid}/edit` | `recordings` | Yes | Owner / Teacher | 60/min | **T**: Unauthorized transcript tampering. Ownership enforced; writes tracked in audit log. | Hardened |
| **16** | `GET` | `/api/transcript/{sid}/edits` | `recordings` | Yes | Authenticated | 60/min | **I**: Edit history disclosure. Ownership verified. | Hardened |
| **17** | `POST` | `/api/transcript/{sid}/mark` | `recordings` | Yes | Authenticated | 120/min | **T**: Line marking tamper. Ownership checked. | Hardened |
| **18** | `POST` | `/api/transcript/{sid}/autohighlight` | `recordings` | Yes | Authenticated | 30/min | **D**: Compute DoS via repeated highlight runs. Ownership checked. | Hardened |
| **19** | `POST` | `/api/transcript/{sid}/speaker` | `recordings` | Yes | Owner / Teacher | 60/min | **T**: Speaker renaming tamper. Ownership checked. | Hardened |
| **20** | `GET` | `/api/transcript/{sid}/note` | `recordings` | Yes | Authenticated | 60/min | **I**: Note disclosure. Ownership checked. | Hardened |
| **21** | `POST` | `/api/transcript/{sid}/note` | `recordings` | Yes | Authenticated | 60/min | **T**: Note tampering. Ownership checked. | Hardened |
| **22** | `POST` | `/api/transcript/{sid}/summary` | `recordings` | Yes | Authenticated | 30/min | **T**: Summary overwrite. Ownership checked. | Hardened |
| **23** | `GET` | `/api/transcript/{sid}/summary` | `recordings` | Yes | Authenticated | 60/min | **I**: Summary disclosure. Ownership checked. | Hardened |
| **24** | `POST` | `/api/terms/learn` | `summaries` | Yes | Authenticated | 60/min | **T**: Vocabulary poisoning. Sanitized length >= 2 chars, isolated per-account file `learned_terms_{id}.json`. | Hardened |
| **25** | `POST` | `/api/summarize` | `summaries` | Yes | Authenticated | 15/min | **D, I**: LLM prompt injection / PII leakage. Obvious PII automatically redacted before LLM call; strict ownership checked. | Hardened |
| **26** | `POST` | `/api/course/summary` | `summaries` | Yes | Authenticated | 15/min | **D**: Resource exhaustion. Bounded input text, PII redacted. | Hardened |
| **27** | `POST` | `/api/course/exam` | `summaries` | Yes | Authenticated | 15/min | **D**: Exam prompt DoS. Input length guards enforced. | Hardened |
| **28** | `POST` | `/api/course/mock` | `summaries` | Yes | Authenticated | 15/min | **D**: Mock exam generation DoS. Bounded length. | Hardened |
| **29** | `POST` | `/api/study` | `summaries` | Yes | Authenticated | 30/min | **I**: Flashcard data leakage. Session ownership enforced. | Hardened |
| **30** | `POST` | `/api/ask` | `summaries` | Yes | Authenticated | 30/min | **I, T**: Prompt injection. Prompt instructs strict adherence to transcript facts; PII pre-redacted. | Hardened |
| **31** | `POST` | `/api/translate` | `summaries` | Yes | Authenticated | 30/min | **D**: Translation API abuse. Supported language validation. | Hardened |
| **32** | `GET` | `/api/tags` | `tags` | Yes | Authenticated | 60/min | **I**: Tags enumeration. Scoped to authenticated user. | Hardened |
| **33** | `POST` | `/api/tags` | `tags` | Yes | Authenticated | 60/min | **T**: Tag tampering. Sanitized inputs. | Hardened |
| **34** | `POST` | `/api/sessions/{sid}/tags` | `tags` | Yes | Authenticated | 60/min | **T**: Session tag tamper. Ownership enforced. | Hardened |
| **35** | `POST` | `/api/sessions/{sid}/title` | `recordings` | Yes | Authenticated | 60/min | **T**: Title renaming tamper. Ownership enforced. | Hardened |
| **36** | `POST` | `/api/sessions/{sid}/course` | `recordings` | Yes | Authenticated | 60/min | **T**: Course reassignment. Ownership enforced. | Hardened |
| **37** | `GET` | `/api/audio/{sid}` | `recordings` | Yes | Authenticated | 30/min | **I, T**: Audio file download / traversal. Ownership verified; path traversal checked with `safe_records_path`. | Hardened |
| **38** | `GET` | `/api/search` | `recordings` | Yes | Authenticated | 30/min | **I, D**: Search regex injection / data leakage. Scoped to owned sessions; query sanitized. | Hardened |
| **39** | `POST` | `/api/shot/{sid}` | `files` | Yes | Authenticated | 20/min | **T, D**: Arbitrary file upload / disk fill. Validates image extension, 25MB limit, `safe_records_path`. | Hardened |
| **40** | `GET` | `/api/shots/{sid}` | `files` | Yes | Authenticated | 60/min | **I**: Whiteboard shots disclosure. Ownership verified. | Hardened |
| **41** | `GET` | `/api/shot/{sid}/{file}` | `files` | Yes | Authenticated | 60/min | **I, T**: Directory traversal. Filename checked with `safe_records_path`. | Hardened |
| **42** | `DELETE` | `/api/shot/{sid}/{shot}` | `files` | Yes | Owner / Teacher | 30/min | **T**: Shot deletion. Ownership enforced. | Hardened |
| **43** | `POST` | `/api/shot/{sid}/{shot}/note` | `files` | Yes | Authenticated | 60/min | **T**: Shot note tampering. Ownership enforced. | Hardened |
| **44** | `GET` | `/api/courses` | `timetable` | Yes | Authenticated | 60/min | **I**: Course metadata read. Scoped to user. | Hardened |
| **45** | `POST` | `/api/courses` | `timetable` | Yes | Authenticated | 30/min | **T**: Course injection. Validated inputs. | Hardened |
| **46** | `PATCH` | `/api/courses/{cid}` | `timetable` | Yes | Owner / Teacher | 30/min | **T**: Course update. Ownership verified. | Hardened |
| **47** | `DELETE` | `/api/courses/{cid}` | `timetable` | Yes | Owner / Teacher | 30/min | **T**: Course deletion. Ownership verified. | Hardened |
| **48** | `GET` | `/api/timetable/bell-schedule` | `timetable` | Yes | Authenticated | 60/min | **I**: Schedule disclosure. Scoped to user. | Hardened |
| **49** | `POST` | `/api/timetable/bell-schedule` | `timetable` | Yes | Authenticated | 30/min | **T**: Bell schedule tamper. Input validated. | Hardened |
| **50** | `POST` | `/api/timetable/import-csv` | `timetable` | Yes | Authenticated | 10/min | **T, D**: Malicious CSV / formula injection. Parsed without shell evaluation; 10MB limit. | Hardened |
| **51** | `POST` | `/api/timetable/import-ics` | `timetable` | Yes | Authenticated | 10/min | **T, D**: Malicious iCalendar file. Safe string parsing. | Hardened |
| **52** | `POST` | `/api/syllabus/upload` | `ocr` | Yes | Authenticated | 10/min | **D, T**: Malicious PDF/DOCX bomb. Max 50MB, local processing via PyMuPDF/docx. | Hardened |
| **53** | `POST` | `/api/import/timetable` | `timetable` | Yes | Authenticated | 10/min | **T**: Timetable import. Validated structure. | Hardened |
| **54** | `POST` | `/api/import/timetable-pdf` | `timetable` | Yes | Authenticated | 10/min | **D**: PDF timetable parsing. Size checked. | Hardened |
| **55** | `GET` | `/api/syllabus` | `timetable` | Yes | Authenticated | 60/min | **I**: Syllabus list. Scoped to account. | Hardened |
| **56** | `GET` | `/api/syllabus/schools` | `timetable` | Yes | Authenticated | 60/min | **I**: Curriculum list. Static AICTE/UGC catalog. | Hardened |
| **57** | `GET` | `/api/syllabus/official/{school}/{course}` | `timetable` | Yes | Authenticated | 60/min | **I, T**: File path traversal. Path sanitized. | Hardened |
| **58** | `GET` | `/api/syllabus/page/{school}/{course}` | `timetable` | Yes | Authenticated | 60/min | **I, T**: Page view traversal. Sanitized path. | Hardened |
| **59** | `GET` | `/api/syllabus/{name}` | `timetable` | Yes | Authenticated | 60/min | **I, T**: Syllabus fetch traversal. Sanitized path. | Hardened |
| **60** | `GET` | `/api/voices` | `privacy` | Yes | Authenticated | 60/min | **I**: Voice list. Scoped to user. | Hardened |
| **61** | `GET` | `/api/voiceprints` | `privacy` | Yes | Authenticated | 60/min | **I**: Biometric voiceprint metadata. User scoped; raw vectors omitted. | Hardened |
| **62** | `POST` | `/api/voiceprints` | `privacy` | Yes | Authenticated | 30/min | **T**: Voice tagging. User scoped. | Hardened |
| **63** | `DELETE` | `/api/voiceprints/{id}` | `privacy` | Yes | Authenticated | 30/min | **T**: Voiceprint deletion. User scoped. | Hardened |
| **64** | `POST` | `/api/voiceprints/delete_all` | `privacy` | Yes | Authenticated | 10/min | **T**: Bulk biometric deletion. Deletes all user voiceprints. | Hardened |
| **65** | `GET` | `/api/schedule` | `timetable` | Yes | Authenticated | 60/min | **I**: Schedule read. Scoped to user. | Hardened |
| **66** | `POST` | `/api/schedule` | `timetable` | Yes | Authenticated | 30/min | **T**: Schedule write. Scoped to user. | Hardened |
| **67** | `GET` | `/api/settings` | `admin` | Yes | Authenticated | 60/min | **I**: Config disclosure. Non-admins cannot see passwords/tokens. | Hardened |
| **68** | `POST` | `/api/settings` | `admin` | Yes | Admin Role | 20/min | **E, T**: Unauthorized configuration modification. Strictly requires admin privileges. | Hardened |
| **69** | `POST` | `/api/share` | `files` | Yes | Authenticated | 30/min | **I**: Unauthorized sharing. Only session owner can generate share keys. | Hardened |
| **70** | `GET` | `/api/shares` | `files` | Yes | Authenticated | 60/min | **I**: Share list disclosure. Scoped to owner. | Hardened |
| **71** | `POST` | `/api/share/{key}/revoke` | `files` | Yes | Authenticated | 30/min | **T**: Share key revocation. Ownership verified. | Hardened |
| **72** | `GET` | `/api/shared/{key}` | `files` | No | Public (Read-Only) | 60/min | **I, T**: Read-only public share view. Uneditable, verified key. | Hardened |
| **73** | `GET` | `/api/class/files` | `files` | Yes | Authenticated | 60/min | **I**: File list. Scoped to owner. | Hardened |
| **74** | `POST` | `/api/class/files` | `files` | Yes | Authenticated | 15/min | **T, D**: Upload attack. Size and extension validated. | Hardened |
| **75** | `GET` | `/api/class/files/{id}` | `files` | Yes | Authenticated | 60/min | **I, T**: File download traversal. Validated path. | Hardened |
| **76** | `DELETE` | `/api/class/files/{id}` | `files` | Yes | Owner | 30/min | **T**: File deletion. Ownership enforced. | Hardened |
| **77** | `GET` | `/api/meeting/history` | `files` | Yes | Authenticated | 60/min | **I**: Meeting history disclosure. Scoped to user. | Hardened |
| **78** | `POST` | `/api/meeting/history` | `files` | Yes | Authenticated | 30/min | **T**: Meeting history write. Scoped to user. | Hardened |
| **79** | `DELETE` | `/api/meeting/history/{id}` | `files` | Yes | Owner | 30/min | **T**: Meeting history deletion. Ownership enforced. | Hardened |
| **80** | `GET` | `/api/meeting/files` | `files` | Yes | Authenticated | 60/min | **I**: Meeting file list. Scoped to user. | Hardened |
| **81** | `POST` | `/api/meeting/files` | `files` | Yes | Authenticated | 15/min | **T, D**: Large PPT/PDF upload. 250MB limit, extension checked. | Hardened |
| **82** | `GET` | `/api/meeting/files/{id}` | `files` | Yes | Authenticated | 60/min | **I, T**: Traversal on meeting download. Path sanitized. | Hardened |
| **83** | `POST` | `/api/meeting/slides` | `files` | Yes | Authenticated | 15/min | **D**: Slide conversion DoS. Validated input. | Hardened |
| **84** | `POST` | `/api/meeting/minutes` | `summaries` | Yes | Authenticated | 15/min | **D, I**: Meeting summary injection. PII pre-redacted. | Hardened |
| **85** | `GET` | `/api/privacy/notices` | `privacy` | No | Public | 60/min | **I**: Notice access. Read-only plain language notice in en, hi, mr. | Hardened |
| **86** | `GET` | `/api/privacy/consent` | `privacy` | Yes | Authenticated | 60/min | **I**: Consent status read. Scoped to caller. | Hardened |
| **87** | `POST` | `/api/privacy/consent` | `privacy` | Yes | Authenticated | 60/min | **T**: Consent change. Scoped to caller; audit logged. | Hardened |
| **88** | `POST` | `/api/privacy/consent/withdraw` | `privacy` | Yes | Authenticated | 60/min | **T**: Consent withdrawal. Halts session immediately; audit logged. | Hardened |
| **89** | `POST` | `/api/privacy/guardian/request` | `privacy` | Yes | Authenticated | 3/10min per IP | **S, D**: Guardian OTP abuse. Throttled, 15-min expiry. | Hardened |
| **90** | `POST` | `/api/privacy/guardian/verify` | `privacy` | Yes | Authenticated | 5/10min per IP | **S**: OTP brute force. Expiring token, attempt tracked. | Hardened |
| **91** | `GET` | `/api/privacy/export` | `privacy` | Yes | Authenticated | 5/day | **I, D**: Massive export DoS / biometric leak. Biometrics strictly excluded; single archive generated. | Hardened |
| **92** | `POST` | `/api/privacy/erasure` | `privacy` | Yes | Authenticated | 5/day | **T**: Accidental or malicious erasure. Re-requires password, cascades complete wipe. | Hardened |
| **93** | `GET` | `/api/privacy/grievance` | `privacy` | Yes | Authenticated | 60/min | **I**: Grievance list disclosure. Scoped to user. | Hardened |
| **94** | `POST` | `/api/privacy/grievance` | `privacy` | Yes | Authenticated | 30/min | **T, D**: Ticket flooding. Scoped to user; SLA tracked. | Hardened |
| **95** | `GET` | `/api/privacy/nomination` | `privacy` | Yes | Authenticated | 60/min | **I**: Nominee disclosure. Scoped to user. | Hardened |
| **96** | `POST` | `/api/privacy/nomination` | `privacy` | Yes | Authenticated | 30/min | **T**: Nominee tamper. Scoped to user. | Hardened |
| **97** | `GET` | `/api/privacy/breach/register` | `privacy` | Yes | Admin Role | 30/min | **E, I**: Breach record disclosure. Strictly requires Admin role. | Hardened |
| **98** | `POST` | `/api/privacy/breach/report` | `privacy` | Yes | Admin Role | 30/min | **E, T**: Breach record tampering. Strictly requires Admin role. | Hardened |
| **99** | `POST` | `/api/privacy/retention/purge` | `privacy` | Yes | Admin / Auth | 10/day | **D**: Unscheduled purge. Restricted to authorized caller. | Hardened |
| **100** | `GET` | `/api/privacy/retention/warnings` | `privacy` | Yes | Authenticated | 60/min | **I**: Warning notices read. Scoped to user. | Hardened |
| **101** | `GET` | `/app` | `static` | No | Public | None | **I**: Frontend SPA entrypoint. Served as static HTML. | Hardened |
| **102** | `GET` | `/m` | `static` | No | Public | None | **I**: Mobile SPA entrypoint. Served as static HTML. | Hardened |

---

## 3. Summary of Resolved Findings & Open Recommendations

### Resolved Vulnerabilities & Engineering Controls
1. **Directory Traversal**: Implemented `safe_records_path()` preventing `../` or absolute path escapes on `records/` files.
2. **Password Hashing**: Replaced PBKDF2 with **Argon2id** (OWASP standard, v=19, m=65536, t=3, p=4), while transparently re-hashing legacy credentials.
3. **Sensitive Biometrics**: Voiceprints excluded from automated portable DSAR exports and gated behind explicit purpose consent.
4. **Data Minimisation in Cooldown**: Plaintext emails in `deleted_emails` replaced with salted SHA-256 hashes (`email_hash`).
5. **Cross-Border Lockdown**: `ALLOW_CROSS_BORDER=false` default enforced across all adapter layers.
6. **Rate Limiting & CSRF**: Sliding-window rate limiters added for authentication and OTP endpoints; CSRF origin checks on state-changing requests.

### Open Institutional & Governance Recommendations
1. **Periodic External Penetration Testing**: Recommend an annual third-party VAPT by a CERT-In empaneled security auditor before institutional launch.
2. **Hardware Security Module (HSM)**: For enterprise deployments, database encryption keys should be managed via cloud HSM (e.g. AWS CloudHSM / KMS Mumbai) rather than environment variables.
