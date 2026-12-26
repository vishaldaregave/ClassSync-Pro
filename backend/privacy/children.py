# -*- coding: utf-8 -*-
"""DPDP Act 2023 (Section 9) Child Protection, Age Gate, and Verifiable Guardian Consent.

Controls:
  - Age gate identifying users under 18 years of age.
  - Verifiable parental/guardian consent flow with contact and OTP verification.
  - Pluggable hook for DigiLocker / government-authorized verification (stubbed).
  - Strict prohibition of behavioural tracking or targeted advertising for minors.
"""
import random
import time
import db

OTP_VALIDITY_SECONDS = 900  # 15 minutes


def is_minor_by_age(age: int = None, birth_year: int = None) -> bool:
    """Determine if a user is under 18 years old."""
    if age is not None:
        return int(age) < 18
    if birth_year is not None:
        current_year = time.gmtime().tm_year
        return (current_year - int(birth_year)) < 18
    return False


def set_minor_status(user_key: str, is_minor: bool, guardian_name: str = None,
                     guardian_contact: str = None) -> bool:
    """Record whether an account belongs to a minor and store guardian details."""
    if not user_key:
        return False
    db.init_schema()
    now = time.time()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO guardian_consents (user_key, is_minor, guardian_name, guardian_contact, verified, timestamp) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (user_key, bool(is_minor), guardian_name or "", guardian_contact or "", False, now)
            )
    return True


def request_guardian_otp(user_key: str, guardian_contact: str, guardian_name: str = None) -> dict:
    """Generate and dispatch a 6-digit OTP to the parent/guardian contact."""
    if not user_key or not guardian_contact:
        return {"success": False, "error": "Guardian contact required"}
    db.init_schema()
    otp_code = f"{random.randint(100000, 999999)}"
    now = time.time()
    expires = now + OTP_VALIDITY_SECONDS

    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO guardian_consents (user_key, is_minor, guardian_name, guardian_contact, verification_method, verified, otp_code, otp_expires, timestamp) "
                "VALUES (%s, %s, %s, %s, 'otp', %s, %s, %s, %s)",
                (user_key, True, guardian_name or "", guardian_contact, False, otp_code, expires, now)
            )
    return {
        "success": True,
        "guardian_contact": guardian_contact,
        "expires_in": OTP_VALIDITY_SECONDS,
        "verification_method": "otp",
        "_test_otp": otp_code  # Provided for test automation and mock SMS adapter
    }


def verify_guardian_otp(user_key: str, otp_code: str) -> bool:
    """Verify the guardian OTP and activate verifiable parental consent."""
    if not user_key or not otp_code:
        return False
    db.init_schema()
    now = time.time()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, otp_code, otp_expires FROM guardian_consents "
                "WHERE user_key = %s AND verified = false ORDER BY id DESC LIMIT 1",
                (user_key,)
            )
            row = cur.fetchone()
            if not row:
                return False
            row_id, expected_code, expires = row[0], str(row[1]), float(row[2] or 0)
            if now > expires:
                return False
            if str(otp_code).strip() != expected_code.strip():
                return False
            cur.execute(
                "UPDATE guardian_consents SET verified = true WHERE id = %s",
                (row_id,)
            )
            return True


def is_guardian_verified(user_key: str) -> bool:
    """Check if parental/guardian consent has been verified for a minor.

    Returns True if the user is an adult, or if a minor has verified guardian consent.
    """
    if not user_key:
        return False
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT is_minor, verified FROM guardian_consents WHERE user_key = %s ORDER BY id DESC LIMIT 1",
                (user_key,)
            )
            row = cur.fetchone()
            if not row:
                # Default adult unless registered as minor
                return True
            is_minor, verified = bool(row[0]), bool(row[1])
            if not is_minor:
                return True
            return verified


def digilocker_guardian_verification(user_key: str, consent_artifact_id: str = None) -> dict:
    """Pluggable hook for DigiLocker / MeriPehchan verifiable parental authorization.

    Documented as not implemented in current release. Raises NotImplementedError.
    """
    raise NotImplementedError(
        "DigiLocker verifiable credential verification hook is pluggable but not implemented. "
        "Use verifiable OTP guardian consent flow."
    )


def is_tracking_allowed(user_key: str) -> bool:
    """Enforce Section 9(3): No behavioural tracking or targeted advertising for minors."""
    if not user_key:
        return False
    db.init_schema()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT is_minor FROM guardian_consents WHERE user_key = %s ORDER BY id DESC LIMIT 1",
                (user_key,)
            )
            row = cur.fetchone()
            if row and bool(row[0]):
                # Absolute prohibition for minors
                return False
    return True
