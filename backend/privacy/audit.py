# -*- coding: utf-8 -*-
"""Audit logging, cross-border transfer controls, and breach register.

Statutory Alignment:
  - DPDP Rule 18 & CERT-In Cyber Security Directions 2022: Append-only processing logs
    retained for at least one year (365 days).
  - DPDP Act Section 16 & Rules 2025: Cross-border transfer restrictions (ALLOW_CROSS_BORDER=false).
  - DPDP Section 8(6) & CERT-In 6-hour reporting: Security breach incident register and runbook linkage.
"""
import secrets
import time

import db


def log_processing_action(user_key: str, action: str, processor: str = "local",
                          data_categories: str = None, cross_border: bool = False,
                          details: str = None) -> bool:
    """Record an append-only audit entry in processing_logs retained >= 1 year."""
    db.init_schema()
    now = time.time()
    try:
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO processing_logs (timestamp, user_key, action, processor, data_categories, cross_border, details) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (now, user_key or "anonymous", action, processor, data_categories or "none", bool(cross_border), details or "")
                )
        return True
    except Exception as e:
        print(f"⚠️ Failed to write audit log: {e}")
        return False


def check_cross_border_guard(cfg: dict, processor_name: str, host: str = None,
                             admin_acknowledged: bool = False, user_key: str = None) -> bool:
    """Enforce data residency guardrail.

    If ALLOW_CROSS_BORDER is false (default), refuses execution.
    If true, requires admin warning acknowledgment and logs every cross-border call.
    """
    allow = bool(cfg.get("allow_cross_border", False))
    if not allow:
        log_processing_action(
            user_key=user_key,
            action="CROSS_BORDER_BLOCKED",
            processor=processor_name,
            cross_border=True,
            details=f"Blocked attempt to reach {processor_name} ({host or 'unknown host'}). ALLOW_CROSS_BORDER=false"
        )
        raise PermissionError(
            f"Cross-border data transfer prohibited: ALLOW_CROSS_BORDER is false. "
            f"Provider '{processor_name}' outside India cannot be invoked."
        )

    if not admin_acknowledged:
        log_processing_action(
            user_key=user_key,
            action="CROSS_BORDER_WARNING_UNACKNOWLEDGED",
            processor=processor_name,
            cross_border=True,
            details=f"Blocked: admin warning not acknowledged for {processor_name}"
        )
        raise PermissionError(
            f"Cross-border data transfer prohibited: Administrator has not acknowledged the cross-border transfer warning."
        )

    # Allowed and acknowledged: Log the egress call
    log_processing_action(
        user_key=user_key,
        action="CROSS_BORDER_TRANSFER",
        processor=processor_name,
        cross_border=True,
        details=f"Cross-border call dispatched to {processor_name} ({host or 'unknown'}) with admin acknowledgement"
    )
    return True


# =========================================================================
# Security Breach Register (Section 8(6) & CERT-In)
# =========================================================================

def record_breach_incident(incident_id: str = None, severity: str = "medium",
                           description: str = "", data_categories: str = None,
                           affected_count: int = 0) -> dict:
    """Record a security incident into the statutory breach register."""
    db.init_schema()
    now = time.time()
    incident_id = incident_id or f"INC-{int(now)}-{secrets.token_hex(3).upper()}"

    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO breach_register (incident_id, timestamp, severity, description, data_categories, affected_count, status) "
                "VALUES (%s, %s, %s, %s, %s, %s, 'investigating')",
                (incident_id, now, severity.lower(), description, data_categories or "personal_data", int(affected_count))
            )

    log_processing_action(
        user_key="system",
        action="SECURITY_INCIDENT_RECORDED",
        details=f"Incident {incident_id} ({severity}): {description}"
    )
    return {
        "incident_id": incident_id,
        "timestamp": now,
        "severity": severity,
        "status": "investigating",
        "affected_count": affected_count,
    }


def update_breach_status(incident_id: str, notified_board: bool = None,
                         notified_cert_in: bool = None, notified_users: bool = None,
                         status: str = None, resolution_notes: str = None) -> bool:
    """Update statutory notification milestones for a security breach."""
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT notified_board, notified_cert_in, notified_users, status, resolution_notes FROM breach_register WHERE incident_id = %s", (incident_id,))
            row = cur.fetchone()
            if not row:
                return False
            nb = bool(row[0]) if notified_board is None else bool(notified_board)
            nc = bool(row[1]) if notified_cert_in is None else bool(notified_cert_in)
            nu = bool(row[2]) if notified_users is None else bool(notified_users)
            st = row[3] if status is None else str(status)
            rn = row[4] if resolution_notes is None else str(resolution_notes)

            cur.execute(
                "UPDATE breach_register SET notified_board = %s, notified_cert_in = %s, notified_users = %s, status = %s, resolution_notes = %s WHERE incident_id = %s",
                (nb, nc, nu, st, rn, incident_id)
            )
            return cur.rowcount > 0


def list_breach_incidents() -> list:
    """Retrieve all recorded security breach incidents."""
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT incident_id, timestamp, severity, description, data_categories, affected_count, "
                "notified_board, notified_cert_in, notified_users, status, resolution_notes FROM breach_register ORDER BY timestamp DESC"
            )
            rows = cur.fetchall()
            return [{
                "incident_id": r[0], "timestamp": r[1], "severity": r[2], "description": r[3],
                "data_categories": r[4], "affected_count": r[5], "notified_board": bool(r[6]),
                "notified_cert_in": bool(r[7]), "notified_users": bool(r[8]), "status": r[9],
                "resolution_notes": r[10]
            } for r in rows]


def get_affected_user_notification_template(incident: dict, lang: str = "en") -> str:
    """Generate statutory breach notification for affected users in English, Hindi, or Marathi."""
    inc_id = incident.get("incident_id", "N/A")
    cat = incident.get("data_categories", "Personal data")
    time_str = time.strftime("%Y-%m-%d %H:%M:%S IST", time.localtime(incident.get("timestamp", time.time())))

    templates = {
        "en": f"""URGENT SECURITY NOTIFICATION: DATA BREACH INTIMATION
Incident Reference: {inc_id}
Date & Time: {time_str}

Dear User,
In accordance with Section 8(6) of the Digital Personal Data Protection Act 2023 and Rule 7 of the DPDP Rules 2025, we are notifying you of a detected security incident that may have affected your personal data.

1. Description of Incident:
A security event was identified affecting: {cat}. Immediate containment protocols were activated to isolate affected components.

2. Impact & Data Categories:
{incident.get("description", "A security anomaly was identified and contained.")}

3. Remedial Actions Taken:
All compromised session tokens were invalidated, credentials rotated, and enhanced firewall monitoring enforced. Both the Data Protection Board of India (DPBI) and CERT-In have been formally intimated.

4. Recommended Actions for You:
- Change your account password immediately.
- Enable two-factor authentication if available.
- Review your active sessions and DSAR export in Settings -> Privacy.

Contact Grievance Officer: privacy@eeclass.local | +91-11-2345-6789
Data Protection Board of India: https://dpbi.gov.in""",

        "hi": f"""अति आवश्यक सुरक्षा सूचना: डेटा उल्लंघन की जानकारी
घटना संदर्भ: {inc_id}
दिनांक और समय: {time_str}

प्रिय उपयोगकर्ता,
डिजिटल व्यक्तिगत डेटा संरक्षण (डीपीडीपी) अधिनियम 2023 की धारा 8(6) और डीपीडीपी नियम 2025 के नियम 7 के अनुसार, हम आपको एक सुरक्षा घटना की सूचना दे रहे हैं जिससे आपका व्यक्तिगत डेटा प्रभावित हो सकता है।

1. घटना का विवरण:
एक सुरक्षा घटना का पता चला जिसने प्रभावित किया: {cat}। आगे के अनधिकृत उपयोग को रोकने के लिए तत्काल सुरक्षा नियंत्रण लागू कर दिए गए हैं।

2. उठाए गए कदम:
सभी समझौता किए गए सत्र टोकन रद्द कर दिए गए हैं, क्रेडेंशियल बदल दिए गए हैं, और सिस्टम को सुरक्षित कर दिया गया है। भारतीय डेटा संरक्षण बोर्ड (DPBI) और सर्ट-इन (CERT-In) को सूचित कर दिया गया है।

3. आपके लिए सलाह:
- तुरंत अपना खाता पासवर्ड बदलें।
- सेटिंग्स -> गोपनीयता में अपनी हालिया गतिविधियों की समीक्षा करें।

संपर्क शिकायत अधिकारी: privacy@eeclass.local | +91-11-2345-6789
भारतीय डेटा संरक्षण बोर्ड: https://dpbi.gov.in""",

        "mr": f"""तातडीची सुरक्षा सूचना: डेटा उल्लंघन माहिती
घटना संदर्भ: {inc_id}
दिनांक आणि वेळ: {time_str}

प्रिय वापरकर्ता,
डिजिटल वैयक्तिक डेटा संरक्षण कायदा 2023 च्या कलम 8(6) आणि डीपीडीपी नियम 2025 च्या नियम 7 अन्वये, आम्ही आपणास सूचित करतो की एका सुरक्षा घटनेमुळे आपला वैयक्तिक डेटा प्रभावित झाला असावा.

1. घटनेचे स्वरूप:
या श्रेणीतील डेटा प्रभावित झाला आहे: {cat}. अनधिकृत प्रवेश रोखण्यासाठी त्वरित सुरक्षा उपाययोजना करण्यात आली आहे.

2. केलेली कारवाई:
सर्व तडजोड केलेले सत्र टोकन रद्द करण्यात आले आहेत, आणि भारतीय डेटा संरक्षण मंडळ (DPBI) तसेच सर्ट-इन (CERT-In) ला अधिकृतरीत्या सूचित केले गेले आहे.

3. आपल्यासाठी शिफारसी:
- कृपया आपला पासवर्ड त्वरित बदला.
- सेटिंग्स -> गोपनीयता मध्ये आपल्या सक्रिय सत्रांचे पुनरावलोकन करा.

तक्रार अधिकारी संपर्क: privacy@eeclass.local | +91-11-2345-6789
डेटा प्रोटेक्शन बोर्ड ऑफ इंडिया: https://dpbi.gov.in"""
    }
    return templates.get(lang.lower(), templates["en"])
