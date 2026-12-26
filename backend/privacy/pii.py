# -*- coding: utf-8 -*-
"""Data minimisation and PII redaction controls aligned with DPDP Act 2023.

Redacts obvious personal identifiable information (PII) before storage and LLM summarisation:
  1. Indian mobile numbers (+91 / 10-digit starting with 6-9)
  2. 12-digit Aadhaar-like numbers (UIDAI format: 4-4-4 or 12 continuous digits)
  3. Email addresses
"""
import re

# Indian phone numbers: +91 with space/dash or standalone 10-digit mobile starting with 6-9
_PHONE_PATTERN = re.compile(
    r'(?:(?:\+91[\-\s]?)|(?:\b0))?[6-9]\d{4}[\-\s]?\d{5}\b'
)

# Aadhaar: 12 digits, typically formatted as 4-4-4, starting with 2-9
_AADHAAR_PATTERN = re.compile(
    r'\b[2-9]\d{3}[\-\s]\d{4}[\-\s]\d{4}\b|\b[2-9]\d{11}\b'
)

# Standard email address pattern
_EMAIL_PATTERN = re.compile(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'
)


def redact_pii(text: str) -> str:
    """Redact Indian phone numbers, Aadhaar-like numbers, and email addresses from text."""
    if not text:
        return text or ""
    # Redact email first to avoid partial numeric/alpha matching
    text = _EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    # Redact Aadhaar before general phone numbers
    text = _AADHAAR_PATTERN.sub("[REDACTED_AADHAAR]", text)
    # Redact phone numbers
    text = _PHONE_PATTERN.sub("[REDACTED_PHONE]", text)
    return text


def contains_pii(text: str) -> bool:
    """Check if text contains any identifiable phone, Aadhaar, or email strings."""
    if not text:
        return False
    return bool(
        _EMAIL_PATTERN.search(text) or
        _AADHAAR_PATTERN.search(text) or
        _PHONE_PATTERN.search(text)
    )
