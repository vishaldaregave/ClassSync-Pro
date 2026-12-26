#!/usr/bin/env python3
"""
scripts/secret_scan.py
Lightweight secret scanner for pre-commit and CI verification.
Scans repository files for hardcoded secrets, private keys, passwords, and tokens.
"""

import os
import re
import sys

# High-risk patterns
SECRET_PATTERNS = [
    (r"(?i)(?:api_key|apikey|secret_key|secretkey|auth_token|access_token|private_key)\s*[:=]\s*['\"][A-Za-z0-9_\-\.]{16,}['\"]", "High-entropy key / token"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "Private key block"),
    (r"(?i)(?:password|passwd|pwd)\s*[:=]\s*['\"][^'\"]{8,}['\"]", "Hardcoded password"),
    (r"ghp_[A-Za-z0-9]{36}", "GitHub Personal Access Token"),
    (r"sk-[A-Za-z0-9]{32,}", "OpenAI / LLM API Key"),
    (r"AKIA[0-9A-Z]{16}", "AWS Access Key ID"),
]

# Patterns or paths to ignore
IGNORE_PATHS = [
    ".git",
    "node_modules",
    "dist",
    "build",
    "out",
    "__pycache__",
    ".pytest_cache",
    "venv",
    ".venv",
    "certs",  # local dev self-signed SSL certs
    "test_all_routes.py",  # test passwords/tokens
    "secret_scan.py",
    "package-lock.json",
    "records",
]

ALLOWED_LITERALS = [
    "test_token",
    "test-token",
    "secret_key = 'test'",
    "admin123",
    "placeholder",
    "your-secret-key",
    "CHANGE_THIS",
    "dummy",
]

def is_ignored(path):
    parts = path.replace("\\", "/").split("/")
    return any(ignored in parts for ignored in IGNORE_PATHS)

def scan_repo(root_dir="."):
    findings = []
    for dirpath, dirnames, filenames in os.walk(root_dir):
        if is_ignored(dirpath):
            continue
        for fname in filenames:
            fpath = os.path.join(dirpath, fname)
            if is_ignored(fpath):
                continue
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    for pattern, desc in SECRET_PATTERNS:
                        matches = re.finditer(pattern, content)
                        for m in matches:
                            matched_text = m.group(0)
                            if any(allowed in matched_text for allowed in ALLOWED_LITERALS):
                                continue
                            line_no = content[:m.start()].count("\n") + 1
                            findings.append((fpath, line_no, desc, matched_text[:50]))
            except Exception as e:
                pass
    return findings

if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    print(f"Scanning {os.path.abspath(root)} for secrets...")
    issues = scan_repo(root)
    if issues:
        print(f"\n[FAIL] Found {len(issues)} potential secret(s):")
        for fpath, lno, desc, snippet in issues:
            print(f"  {fpath}:{lno} - [{desc}] {snippet}")
        sys.exit(1)
    else:
        print("\n[PASS] No secrets detected.")
        sys.exit(0)
