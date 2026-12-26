# DPDP Act 2023 & DPDP Rules 2025 Compliance Architecture

> [!CAUTION]
> **LEGAL CAVEAT**: This document and the accompanying software components represent **engineering controls designed to support compliance** with Indian privacy and data protection legislation. They do not constitute formal legal advice, legal certification, or a guarantee of statutory immunity. Final legal compliance depends on organizational policies, institutional governance, executed Data Processing Agreements (DPAs), and formal review by qualified legal counsel.

---

## 1. Verified Statutory Reference & Official Timetable

The architecture of EEClass India is designed against the **Digital Personal Data Protection Act, 2023 (Act No. 22 of 2023)** and the **Digital Personal Data Protection Rules, 2025** notified by the Ministry of Electronics and Information Technology (MeitY) on **14 November 2025** (verified at [meity.gov.in](https://www.meity.gov.in)):

| Statutory Provision | Official Notification / Effective Date | Description & Operational Impact | System Status |
|---|---|---|---|
| **DPDP Act, 2023** | Enacted: 11 August 2023 | Principal statute governing the processing of digital personal data in India. | Baseline Architecture |
| **Rules 1, 2, 17–21** | **Took effect at publication (14 Nov 2025)** | Preliminary definitions, general powers, appeal procedures, and transitional mechanisms. | **Implemented** |
| **Rules 3, 5–16, 22, 23** | **Applies 18 months later (~14 May 2027)** | Core substantive obligations: Notice (Rule 3), breach notifications (Rule 7), reasonable security safeguards (Rule 8), data principal rights (Rules 9–13), and retention schedules. | **Implemented in advance** |
| **Rule 4 (Consent Managers)** | **Later date to be notified by MeitY** | Registration, technical standards, and interoperability framework for Consent Managers. | *Reserved / Architecture Hook* |
| **CERT-In Directions 2022** | In force (28 April 2022) | Mandatory 6-hour cybersecurity incident reporting and 180-day/1-year log retention requirements. | **Implemented** |

---

## 2. Fourth Schedule Analysis: Educational Institution Exemptions

Under Section 9 of the DPDP Act 2023, data fiduciaries face strict obligations when processing personal data of children (defined as individuals under 18 years of age):
1. **Section 9(1)**: Requirement to obtain verifiable parental/guardian consent.
2. **Section 9(2)**: Prohibition against processing that is likely to cause detrimental effect on the well-being of a child.
3. **Section 9(3)**: Absolute prohibition against behavioural tracking, targeted advertising, or monitoring directed at children.

### Official Scope of the Fourth Schedule (DPDP Rules 2025)
The Fourth Schedule provides conditional exemptions for accredited educational institutions (schools, colleges, universities recognized by AICTE, UGC, or State Education Boards):
- **Exemption Granted**: Educational institutions are exempted from the Section 9(3) restriction against tracking or monitoring student learning activity, provided such activity is undertaken **strictly for educational evaluation, academic performance assessment, classroom attendance, and institutional LMS management**.
- **Exemptions NOT Granted (What Does NOT Apply)**:
  - The Fourth Schedule **does NOT** exempt educational institutions from obtaining verifiable parental consent under Section 9(1).
  - The Fourth Schedule **does NOT** exempt institutions from itemised plain-language notices (Section 5 / Rule 3).
  - The Fourth Schedule **does NOT** waive security safeguards, breach reporting (Section 8(6)), or data principal rights of access, correction, and erasure (Sections 11–14).
  - The Fourth Schedule **does NOT** permit commercial profiling, targeted advertising, or transferring student classroom data to unauthorized commercial AI model trainers.

### Engineering Controls Enforced in EEClass India
1. **Age Gate & Verifiable Guardian Consent**: Any student under 18 must have verifiable guardian consent recorded via OTP verification (`backend/privacy/children.py`).
2. **Zero Behavioural Tracking**: All analytics, profiling, and advertising hooks are disabled by default for minor accounts (`is_tracking_allowed() == False`).
3. **Data Minimisation**: Lecture recordings process speech solely for live academic transcription and structured notes; audio storage is disabled by default and restricted to a 0–30 day retention ceiling.

---

## 3. Control-by-Control Compliance Implementation Table

| # | Statutory / Regulatory Requirement | Engineering Control / Feature | File(s) | Implementation Status |
|---|---|---|---|---|
| **1** | **Itemised Multilingual Notice (Rule 3)** | Plain-language notice in English, Hindi, and Marathi detailing data categories, purposes, retention, contact info, withdrawal, and complaints. | `backend/privacy/consent.py`<br>`backend/service/server.py` | **Complete** |
| **2** | **Purpose-Specific Granular Consent** | Independent toggles for `recording`, `voiceprint`, `ai_summary`, `translation`, `third_party`. Stored with timestamp, notice version, language. | `backend/privacy/consent.py`<br>`backend/service/db.py` | **Complete** |
| **3** | **Easy Consent Withdrawal** | One-click withdrawal via API (`/api/privacy/consent/withdraw`); immediately terminates active recording session within one request. | `backend/privacy/consent.py`<br>`backend/service/server.py` | **Complete** |
| **4** | **Sensitive Biometric Safeguards** | Voiceprints treated as sensitive; OFF by default; explicit opt-in required; excluded from DSAR exports; deleted on request. | `backend/service/speaker.py`<br>`backend/service/voiceprint.py`<br>`backend/privacy/rights.py` | **Complete** |
| **5** | **Children Age Gate & Guardian Consent** | Age detection (`is_minor_by_age`), parental contact capture, OTP verification flow, pluggable DigiLocker hook. | `backend/privacy/children.py`<br>`backend/service/accounts.py` | **Complete** |
| **6** | **Zero Minor Tracking (Section 9(3))** | Absolute prohibition of behavioral tracking, advertising, or profiling for minor student accounts. | `backend/privacy/children.py` | **Complete** |
| **7** | **Right to Access (DSAR Export, Sec 11)** | Self-service ZIP archive export containing profile, consents, guardian records, transcripts, summaries, and notes (biometrics excluded). | `backend/privacy/rights.py`<br>`backend/service/server.py` | **Complete** |
| **8** | **Right to Erasure (Cascading, Sec 12)** | Complete cascading erasure of DB rows, audio files, transcripts, summaries, embeddings, thumbnails, and learned terms. | `backend/privacy/rights.py`<br>`backend/service/server.py` | **Complete** |
| **9** | **Hashed Deletion Cooldown** | Prevents re-registration cooldown abuse by storing SHA-256 salted hashes rather than plaintext emails in `deleted_emails`. | `backend/service/accounts.py`<br>`backend/service/db.py` | **Complete** |
| **10** | **Right of Grievance Redressal (Sec 13)** | Self-service ticket form, named Grievance Officer from config, SLA tracking (24h ack, 7-day resolution), DPBI escalation link. | `backend/privacy/rights.py`<br>`backend/service/server.py` | **Complete** |
| **11** | **Right to Nominate (Sec 14)** | Self-service API and DB store to designate a nominee in the event of death or incapacity. | `backend/privacy/rights.py`<br>`backend/service/server.py` | **Complete** |
| **12** | **Configurable Data Retention** | Configurable retention per data type (audio 0–30 days, transcripts 365 days, processing logs 365 days) with automated purge job. | `backend/privacy/retention.py`<br>`backend/service/config.example.json` | **Complete** |
| **13** | **48-Hour Pre-Purge Notification** | Automated detection and queuing of warning notices at least 48 hours before automated data deletion. | `backend/privacy/retention.py`<br>`backend/service/db.py` | **Complete** |
| **14** | **1-Year Audit Log Retention** | Append-only processing logs retained for >= 365 days under DPDP Rule 18 and CERT-In directions. | `backend/privacy/audit.py`<br>`backend/service/db.py` | **Complete** |
| **15** | **Data Minimisation & PII Redaction** | Audio saving disabled by default; automatic regex redaction of Indian phone numbers, Aadhaar-like numbers, and emails from summaries. | `backend/privacy/pii.py`<br>`backend/service/summarize.py` | **Complete** |
| **16** | **Breach Register & Runbook (Sec 8(6))** | Security incident register table, CERT-In 6-hour intimation workflow, and multilingual user notification templates. | `backend/privacy/audit.py`<br>`docs/INCIDENT_RESPONSE.md` | **Complete** |
| **17** | **Processors Register** | Complete mapping of hosting, ASR, SMS, email, and LLM processors with locations and DPA status placeholders. | `docs/PROCESSORS.md` | **Complete** |
| **18** | **Cross-Border Transfer Guardrail** | `ALLOW_CROSS_BORDER=false` default switch; external adapters outside India refuse to run unless enabled and admin-acknowledged. | `backend/privacy/audit.py`<br>`backend/service/config.example.json` | **Complete** |

---

## 4. Not Done / Needs Legal Review

The following items cannot be resolved solely through engineering code and require institutional, organizational, or legal action prior to enterprise deployment:
1. **Formal Terms of Service (ToS) & Institutional Privacy Policy**: The plain-language notices provided in the software must be reviewed and countersigned by the educational institution's legal counsel.
2. **Executed Data Processing Agreements (DPAs)**: The blank fields in `docs/PROCESSORS.md` must be completed with executed contract IDs from cloud vendors (e.g. AWS India, Azure India, Sarvam AI).
3. **Data Protection Officer (DPO) Appointment**: If the deploying institution or service operator is notified by the Central Government as a **Significant Data Fiduciary (SDF)** under Section 10, a formal DPO based in India must be formally designated.
4. **DigiLocker Government Verifiable Consent Integration**: The current codebase provides a pluggable architectural hook (`backend/privacy/children.py:digilocker_guardian_verification`) and relies on SMS OTP verification as the production default. Production integration with the national DigiLocker API requires institutional onboarding with the National e-Governance Division (NeGD).
5. **MeitY Registered Consent Manager (Rule 4)**: The MeitY Consent Manager API specifications are awaiting final technical notification. When notified, the consent management interface must be registered with an authorized Consent Manager.

---

## 5. Data Protection Impact Assessment (DPIA) Template

*(Relevant under Section 10(2)(c) of the DPDP Act 2023 if the deployment is designated as a Significant Data Fiduciary)*

### Step 1: Description of Processing Operation
- **Nature of Processing**: Automated real-time speech recognition, lecture transcription, speaker identification, and structured AI summary generation in higher education classrooms.
- **Data Categories**: Classroom speech audio, real-time textual transcripts, acoustic speaker voiceprints, whiteboard snapshot images, teacher and student account credentials.
- **Volume & Scale**: Estimated [NUMBER] students and [NUMBER] faculty members across [INSTITUTION_NAME].

### Step 2: Assessment of Necessity and Proportionality
- **Purpose Alignment**: Processing is strictly limited to facilitating accessibility, bilingual lecture understanding, student revision notes, and study aid generation.
- **Data Minimisation Measures**: Audio storage is disabled by default (transcripts only); audio retention is capped at 0–30 days; PII (phones, Aadhaar, emails) is automatically redacted before LLM summarisation.
- **Consent Granularity**: Purpose-specific opt-ins provided for live recording, biometric voiceprints, AI summaries, translation, and cloud adapters.

### Step 3: Risk Assessment for Data Principals
| Identified Privacy Risk | Likelihood | Impact | Severity | Engineering Control / Mitigation | Residual Risk |
|---|---|---|---|---|---|
| Unauthorized voice cloning via voiceprints | Low | Critical | High | Voiceprints OFF by default; excluded from DSAR exports; stored on-premises; deleted on request | Negligible |
| Minor student monitoring without parental consent | Medium | High | High | Age gate; verifiable guardian OTP; zero behavioural tracking under Section 9(3) | Low |
| Data breach of confidential classroom discussions | Low | High | Medium | Local network execution; TLS 1.3 encryption; CERT-In 6h & DPBI intimation runbook | Low |
| Cross-border transfer without statutory safeguards | Low | Critical | High | Hardcoded `ALLOW_CROSS_BORDER=false` guardrail; local ASR/LLM defaults | Zero |

### Step 4: Sign-off and Governance
- **Prepared By (Engineering Lead)**: ___________________________ Date: ____________
- **Reviewed By (Grievance Officer / DPO)**: ____________________ Date: ____________
- **Approved By (Institutional Head / Dean)**: ___________________ Date: ____________
