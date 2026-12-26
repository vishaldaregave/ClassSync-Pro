# Security Incident Response Runbook & Breach Register Protocol

> [!IMPORTANT]
> **Engineering Controls for Statutory Compliance**: This runbook provides operational engineering workflows to support reporting under Section 8(6) of the Digital Personal Data Protection (DPDP) Act 2023, Rule 7 of the DPDP Rules 2025, and CERT-In Cyber Security Directions (No. 20(3)/2022-CERT-In dated 28 April 2022).
> These procedures do not constitute formal legal counsel; operators must coordinate with institutional legal counsel during any live incident.

---

## 1. Incident Classification & Severity Matrix

| Severity Level | Operational Criteria | CERT-In Window | DPDP Board Intimation | User Notification |
|---|---|---|---|---|
| **P1 - Critical** | Direct compromise of production database, plaintext credential dump, exfiltration of audio/transcripts, unauthorized access to minor student accounts | **Within 6 hours** | **Promptly** (initial notice within 24h; comprehensive report within 72h) | Mandatory without undue delay |
| **P2 - High** | Unauthorized access to session metadata or transcripts of a single classroom, suspicious privilege escalation attempt, persistent malicious scanning | **Within 6 hours** (if security compromise confirmed) | Within 48 hours if personal data risk exists | Notification recommended if risk to data principals |
| **P3 - Medium** | Denial of service against local ASR worker, failed brute-force attacks contained by rate limits, unverified bug report with no observed exploitation | Internal recording; report to CERT-In if service interruption exceeds threshold | Logged in internal breach register | Not required unless personal data was exposed |
| **P4 - Low / Informational** | Non-exploitable port scans, blocked cross-border egress attempts, local configuration warnings | Internal audit log only | Logged in internal breach register | None |

---

## 2. Statutory Reporting Timelines

### A. CERT-In Mandatory 6-Hour Reporting
Under Direction 20(3)/2022-CERT-In, cyber security incidents of specified categories must be reported to the Indian Computer Emergency Response Team (CERT-In) within **6 hours** of noticing or being brought to notice of such incidents:
- **Email**: `incident@cert-in.org.in`
- **Phone**: `+91-1800-11-4949` / `+91-11-2436-8572`
- **Portal**: https://www.cert-in.org.in
- **Required Details**: Nature of incident, affected systems, IP addresses, timestamps (in IST with NTP sync reference), preliminary impact assessment.

### B. Data Protection Board of India (DPBI) Intimation
Under Section 8(6) of the DPDP Act 2023 and Rule 7 of the DPDP Rules 2025:
- **Initial Intimation**: Dispatched promptly (recommended within 24 hours of confirmation of personal data breach).
  - Scope: Description of breach, categories of personal data (audio, transcripts, credentials, biometrics, minor student records), estimated number of affected data principals, immediate mitigation measures taken.
- **Detailed Investigation Report**: Submitted to DPBI within the prescribed statutory timeframe (standard 72 hours from confirmation).
  - Scope: Root-cause analysis, forensic findings, external processors involved, long-term remedial controls.

---

## 3. Step-by-Step Incident Response Workflow

```mermaid
flowchart TD
    A["Phase 1: Detection & Triage"] --> B{"Personal Data Compromised?"}
    B -- Yes --> C["Phase 2: Immediate Containment"]
    B -- No --> D["Internal Containment & Logging"]
    C --> E["CERT-In Intimation (< 6 Hours)"]
    C --> F["DPDP Board Initial Intimation (Prompt)"]
    C --> G["Phase 3: Forensic Eradication"]
    G --> H["Phase 4: Affected User Notification"]
    H --> I["Phase 5: DPBI Detailed Report (< 72 Hours)"]
    I --> J["Phase 6: Post-Mortem & Control Hardening"]
```

### Phase 1: Detection, Identification & Triage
1. Identify the alert source (e.g. `processing_logs` table anomaly, abnormal API access spikes, unauthorized token generation).
2. Record the incident in the system breach register using the admin API:
   ```bash
   POST /api/privacy/breach/report
   {
     "incident_id": "INC-202611-001",
     "severity": "critical",
     "description": "Unauthorized access detected on lecture transcripts",
     "data_categories": "transcripts, user emails",
     "affected_count": 42
   }
   ```
3. Establish an incident response channel and assign the Incident Commander and Grievance Officer.

### Phase 2: Immediate Containment
1. Invalidate all active session tokens immediately:
   ```sql
   DELETE FROM auth_sessions;
   ```
2. Isolate compromised network boundaries or revoke API keys for external adapters.
3. If classroom recording is actively compromised, trigger immediate session cessation:
   ```bash
   POST /api/privacy/consent/withdraw
   {"all": true}
   ```

### Phase 3: Eradication & Remediation
1. Identify exploited vulnerability (e.g. outdated dependency, weak password, configuration leak).
2. Rotate all service credentials, secrets in `config.json`, and database passwords.
3. Review audit logs in `processing_logs` for any cross-border egress or unauthorized queries.

### Phase 4: Statutory Intimation (CERT-In & DPBI)
1. Send CERT-In 6-hour intimation to `incident@cert-in.org.in`.
2. Dispatch DPBI initial notification at https://dpbi.gov.in.
3. Update the statutory status in the breach register:
   ```bash
   POST /api/privacy/breach/report
   {
     "incident_id": "INC-202611-001",
     "update": true,
     "notified_board": true,
     "notified_cert_in": true,
     "status": "contained"
   }
   ```

### Phase 5: Affected User Notification
Deliver plain-language notifications to all affected data principals in English, Hindi, or Marathi using the approved templates in Section 4.

---

## 4. Affected-User Notification Templates

### English Notification Template
```text
Subject: URGENT SECURITY NOTIFICATION: Personal Data Incident Intimation
Incident Reference: [INCIDENT_ID]
Date: [DATE_TIME_IST]

Dear User,

In accordance with Section 8(6) of the Digital Personal Data Protection Act 2023 and Rule 7 of the DPDP Rules 2025, we are notifying you of a detected security incident that may have affected your personal data stored on EEClass India.

1. Description of the Incident:
A security event was identified on [DATE] involving [AFFECTED_DATA_CATEGORIES, e.g. lecture transcripts and account profile details]. 

2. Potential Impact on You:
The unauthorized exposure may have involved your recorded lecture notes or account details. Voiceprints (biometric vectors) were NOT compromised as they are stored with separate cryptographic safeguards.

3. Remedial Actions Taken:
- Immediate isolation of affected components and invalidation of all session tokens.
- Formal intimation dispatched to the Data Protection Board of India (DPBI) and CERT-In.
- Rotation of administrative and database access credentials.

4. Recommended Steps for You:
- Change your account password immediately upon your next login.
- Review your active sessions and stored files in Settings -> Privacy.
- Exercise your Right of Erasure if you wish to permanently delete past lecture transcripts.

For assistance or grievances, contact our Grievance Officer:
Name: [GRIEVANCE_OFFICER_NAME]
Email: [GRIEVANCE_OFFICER_EMAIL]
Phone: [GRIEVANCE_OFFICER_PHONE]

You may also lodge a complaint directly with the Data Protection Board of India at https://dpbi.gov.in.
```

### Hindi Notification Template (हिंदी)
```text
विषय: अति आवश्यक सुरक्षा सूचना: व्यक्तिगत डेटा घटना की जानकारी
घटना संदर्भ: [INCIDENT_ID]
दिनांक: [DATE_TIME_IST]

प्रिय उपयोगकर्ता,

डिजिटल व्यक्तिगत डेटा संरक्षण (डीपीडीपी) अधिनियम 2023 की धारा 8(6) और डीपीडीपी नियम 2025 के नियम 7 के अनुसार, हम आपको सूचित करते हैं कि एक सुरक्षा घटना का पता चला है जिससे आपका व्यक्तिगत डेटा प्रभावित हुआ हो सकता है।

1. घटना का विवरण:
[DATE] को एक सुरक्षा घटना की पहचान की गई जिसमें [AFFECTED_DATA_CATEGORIES, उदा. व्याख्यान ट्रांसक्रिप्ट और खाता विवरण] शामिल थे।

2. उठाए गए सुरक्षा कदम:
- प्रभावित सर्वर घटकों को तुरंत अलग कर दिया गया और सभी सत्र टोकन रद्द कर दिए गए।
- भारतीय डेटा संरक्षण बोर्ड (DPBI) और सर्ट-इन (CERT-In) को वैधानिक सूचना दे दी गई है।
- पासवर्ड और प्रमाणीकरण सुरक्षा को कड़ा कर दिया गया है।

3. आपके लिए अनुशंसित कदम:
- अगली बार लॉग इन करते ही तुरंत अपना खाता पासवर्ड बदलें।
- सेटिंग्स -> गोपनीयता में अपनी ट्रांसक्रिप्ट और डेटा की समीक्षा करें।

शिकायत निवारण अधिकारी संपर्क:
नाम: [GRIEVANCE_OFFICER_NAME]
ईमेल: [GRIEVANCE_OFFICER_EMAIL]
फ़ोन: [GRIEVANCE_OFFICER_PHONE]

भारतीय डेटा संरक्षण बोर्ड पोर्टल: https://dpbi.gov.in
```

### Marathi Notification Template (मराठी)
```text
विषय: तातडीची सुरक्षा सूचना: वैयक्तिक डेटा घटना माहिती
घटना संदर्भ: [INCIDENT_ID]
दिनांक: [DATE_TIME_IST]

प्रिय वापरकर्ता,

डिजिटल वैयक्तिक डेटा संरक्षण कायदा 2023 च्या कलम 8(6) आणि डीपीडीपी नियम 2025 च्या नियम 7 अन्वये, आम्ही आपणास सूचित करतो की एका सुरक्षा घटनेमुळे आपला वैयक्तिक डेटा प्रभावित झाला असावा.

1. घटनेचे स्वरूप:
[DATE] रोजी निदर्शनास आलेल्या घटनेत [AFFECTED_DATA_CATEGORIES, उदा. व्याख्यान उतारे आणि खाते तपशील] प्रभावित झाले आहेत.

2. केलेली तात्काळ कारवाई:
- सर्व सक्रिय सत्र टोकन रद्द करण्यात आले आहेत आणि प्रणाली सुरक्षित करण्यात आली आहे.
- भारतीय डेटा संरक्षण मंडळ (DPBI) तसेच सर्ट-इन (CERT-In) कडे अधिकृत तक्रार नोंदवली आहे.

3. आपल्यासाठी शिफारसी:
- कृपया आपल्या खात्याचा पासवर्ड त्वरित बदला.
- सेटिंग्ज -> गोपनीयता मध्ये जाऊन आपल्या डेटाची तपासणी करा.

तक्रार निवारण अधिकारी संपर्क:
नाव: [GRIEVANCE_OFFICER_NAME]
ईमेल: [GRIEVANCE_OFFICER_EMAIL]
फोन: [GRIEVANCE_OFFICER_PHONE]

डेटा प्रोटेक्शन बोर्ड ऑफ इंडिया पोर्टल: https://dpbi.gov.in
```


---

## 5. Designated Point of Contact (PoC) for CERT-In

In compliance with Direction No. 20(3)/2022-CERT-In (Annexure I), all service providers, intermediaries, data centres, and bodies corporate must designate a Point of Contact (PoC) to liaise with CERT-In on cyber incident reporting and directions.

### Organizational Contact Details Placeholder
`	ext
Organisation Name:      EEClass India Educational Platform
Designated Officer:     [CISO_NAME / INCIDENT_COMMANDER_NAME]
Designation:            Chief Information Security Officer (CISO) / Grievance Officer
Official Email:         security@eeclass.in / incident-response@eeclass.in
Telephone:              +91-11-[LANDLINE_NUMBER]
24x7 Mobile:            +91-[10_DIGIT_MOBILE]
Postal Address:         [OFFICE_ADDRESS, PIN_CODE], India
CERT-In Registration:   Submitted via Annexure-I format to incident@cert-in.org.in
`

---

## 6. CERT-In 6-Hour Incident Report Template

Under Direction 20(3)/2022-CERT-In, cyber incidents matching any of the 20 statutory categories must be formally reported to CERT-In within **6 hours** of detection using the standardized template below.

### Statutory Reporting Email Template
**To**: incident@cert-in.org.in  
**CC**: [GRIEVANCE_OFFICER_EMAIL], [LEGAL_COUNSEL_EMAIL]  
**Subject**: STATUTORY CYBER INCIDENT REPORT (Under 6-Hour CERT-In Directions) - [INCIDENT_REF]  
**Priority**: High  

`	ext
================================================================================
FORMAL CYBER SECURITY INCIDENT INTIMATION TO CERT-IN
(Pursuant to Section 70B(6) of the IT Act 2000 and CERT-In Directions No. 20(3)/2022-CERT-In)
================================================================================

1. GENERAL INFORMATION:
   a. Organisation Name:         EEClass India Platform
   b. Reporting Officer:         [NAME], [DESIGNATION]
   c. Contact Phone / Mobile:    +91-[PHONE] / +91-[MOBILE]
   d. Incident Reference ID:     INC-[YYYYMMDD]-[SEQ]

2. INCIDENT CHRONOLOGY (Synced to NIC/NPL Indian Standard Time):
   a. Date & Time of Occurrence: [YYYY-MM-DD HH:MM:SS] IST (NTP Reference: samay1.nic.in)
   b. Date & Time of Detection:  [YYYY-MM-DD HH:MM:SS] IST
   c. Reporting Elapsed Time:    [X hours, < 6 hours mandatory window]

3. AFFECTED INFRASTRUCTURE & LOCATION:
   a. Hostname / System ID:      [e.g., prod-api-01.ap-south-1.internal]
   b. IP Addresses (Public/LAN): [PUBLIC_IP] / [PRIVATE_IP]
   c. Physical Jurisdiction:     India Region (AWS ap-south-1 / Local Campus Server)
   d. System Role:               [Classroom Live ASR & Transcription Gateway]

4. CLASSIFICATION OF INCIDENT (As per CERT-In Schedule):
   [Select applicable category/categories]:
   [ ] Unauthorized access of IT systems/data
   [ ] Data Breach / Data Leak (transcripts, audio, account profiles)
   [ ] Identity Theft, Spoofing, or Phishing Attacks
   [ ] Denial of Service (DoS / DDoS)
   [ ] Malicious Code Attacks (Ransomware, Trojan, Spyware)
   [ ] Compromise of Critical Systems / Applications
   [ ] Attack on Database / Configuration Tampering

5. SYMPTOMS & TECHNICAL OBSERVATIONS:
   a. Indicators of Compromise:  [IP addresses, suspicious hash values, unauthorized sessions]
   b. Attack Vector:             [e.g., Exploitation of outdated dependency, brute-force bypass]
   c. Affected Account Volume:   [Number of data principals affected]
   d. Biometric Impact:          VOICEPRINTS NOT EXFILTRATED (Cryptographically isolated)

6. CONTAINMENT & ERADICATION ACTIONS TAKEN:
   a. Revocation of active sessions (auth_sessions table cleared for affected users)
   b. Network isolation of affected worker nodes
   c. Rotation of database, API keys, and JWT secrets
   d. Preservation of memory dump and append-only audit logs

7. PRESERVATION OF FORENSIC EVIDENCE:
   a. Audit Log Checksum (SHA-256): [SHA256_OF_RECORDS_AUDIT_LOG]
   b. Evidence Storage Location:    India-region encrypted archive
   c. Retention Guarantee:          Retained for 180 days within Indian jurisdiction

Submitted By:
[SIGNATURE_NAME]
Designated Point of Contact / Incident Commander
EEClass India
`

---

## 7. Forensic Evidence Preservation Protocol

To comply with CERT-In requirements and Indian evidentiary standards (Sections 65B of the Indian Evidence Act / Section 63 of Bharatiya Sakshya Adhiniyam 2023):

1. **ICT System Logs Retention (Mandatory 180 Days)**:
   - All server access logs, authentication logs, and data processing events must be maintained in structured JSON format (
ecords/audit/audit_YYYYMMDD.jsonl) for **minimum 180 days** within Indian jurisdiction.
   - Logs are append-only. Deletion or modification of audit log files prior to 180 days is prohibited.

2. **Volatile Memory & State Capture**:
   - Before rebooting or terminating a compromised container/VM, take a memory dump (gcore or live memory snapshot).
   - Capture current network connections (ss -tulpn or 
etstat -ano).

3. **Cryptographic Integrity & Chain of Custody**:
   - Compute SHA-256 checksums immediately upon log file archiving or disk snapshot creation:
     `ash
     sha256sum records/audit/audit_*.jsonl > audit_hashes.sha256
     `
   - Record every transfer of forensic evidence in a signed Chain of Custody log sheet with timestamps, handler identity, and hash verification.

4. **India Jurisdiction Storage Requirement**:
   - Forensic snapshots and backup archives must remain strictly within Indian territory (local secure storage or S3 p-south-1 bucket). No forensic data containing user transcripts or student personal data may be copied to overseas servers.
