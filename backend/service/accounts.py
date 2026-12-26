# -*- coding: utf-8 -*-
"""User accounts + session tokens (backed by database layer).

Passwords are protected using Argon2id (OWASP recommended standard).
Existing PBKDF2-HMAC-SHA256 hashes are automatically verified and transparently
re-hashed to Argon2id upon next successful login.

Deleted emails are hashed (SHA-256) before storing in deleted_emails to satisfy DPDP data minimisation.
All authentication events are recorded to the append-only structured audit log.
"""
import hashlib
import os
import secrets
import time

import db
import audit_logger

_HAVE_ARGON2 = False
try:
    from argon2 import PasswordHasher
    from argon2.exceptions import VerifyMismatchError, InvalidHashError
    _ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)
    _HAVE_ARGON2 = True
except Exception:
    _ph = None

_ITERS = 600_000                   # OWASP fallback for pbkdf2-hmac-sha256
_SESSION_TTL = 30 * 86400          # sessions expire after 30 days
_DELETE_COOLDOWN = 3 * 86400       # a deleted account's email can't re-register for 3 days


def _hash_pw(pw: str) -> str:
    """Hash password using Argon2id if available, falling back to PBKDF2-HMAC-SHA256."""
    if _HAVE_ARGON2 and _ph is not None:
        return _ph.hash(pw)
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, _ITERS)
    return f"pbkdf2_sha256${_ITERS}${salt.hex()}${dk.hex()}"


def _verify_pw(pw: str, stored: str) -> tuple[bool, bool]:
    """Verify password against stored hash. Returns (is_valid, needs_rehash)."""
    if not stored:
        return False, False

    # 1. Argon2id hash
    if stored.startswith("$argon2"):
        if not _HAVE_ARGON2 or _ph is None:
            return False, False
        try:
            _ph.verify(stored, pw)
            return True, _ph.check_needs_rehash(stored)
        except Exception:
            return False, False

    # 2. Legacy PBKDF2-HMAC-SHA256
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _algo, iters, salt_hex, hash_hex = stored.split("$")
            dk = hashlib.pbkdf2_hmac(
                "sha256", pw.encode("utf-8"), bytes.fromhex(salt_hex), int(iters))
            valid = secrets.compare_digest(dk.hex(), hash_hex)
            # If valid and argon2 is available, mark as needing upgrade to argon2id
            return valid, (_HAVE_ARGON2 and valid)
        except Exception:
            return False, False

    return False, False


class Accounts:
    def __init__(self, dir_: str):
        self.dir = dir_
        try:
            os.makedirs(dir_, exist_ok=True)
        except Exception:
            pass
        db.init_schema()

    @staticmethod
    def _norm(email: str) -> str:
        return (email or "").strip().lower()

    # ---------- public ----------
    def register(self, email, name, password, role=None, is_minor=False, age=None):
        email = self._norm(email)
        if not email or "@" not in email:
            raise ValueError("Invalid email format")
        if len((password or "")) < 6:
            raise ValueError("Password must be at least 6 characters")
        msg = self.cooldown_error(email)
        if msg:
            raise ValueError(msg)
        name = (name or email.split("@")[0]).strip()
        role = role or "user"
        pw = _hash_pw(password)
        created = time.strftime("%Y-%m-%d %H:%M:%S")

        minor_flag = bool(is_minor)
        if age is not None:
            try:
                minor_flag = int(age) < 18
            except Exception:
                pass

        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM accounts WHERE email = %s", (email,))
                if cur.fetchone():
                    raise ValueError("This email is already registered")
                cur.execute(
                    "INSERT INTO accounts (email, name, role, pw, created) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (email, name, role, pw, created))

        if minor_flag:
            try:
                from privacy import children
                children.set_minor_status(email, True)
            except Exception:
                pass

        audit_logger.log_audit_event(
            category="AUTHENTICATION",
            action="USER_REGISTERED",
            user_key=email,
            details={"name": name, "role": role, "is_minor": minor_flag}
        )

        return self._issue(email)

    def exists(self, email):
        email = self._norm(email)
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM accounts WHERE email = %s", (email,))
                return cur.fetchone() is not None

    def login(self, email, password):
        email = self._norm(email)
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pw FROM accounts WHERE email = %s", (email,))
                row = cur.fetchone()
        if not row:
            audit_logger.log_audit_event(
                category="AUTHENTICATION",
                action="LOGIN_FAILED_UNKNOWN_USER",
                user_key=email
            )
            raise ValueError("Incorrect email or password")

        valid, needs_rehash = _verify_pw(password or "", row[0])
        if not valid:
            audit_logger.log_audit_event(
                category="AUTHENTICATION",
                action="LOGIN_FAILED_BAD_PASSWORD",
                user_key=email
            )
            raise ValueError("Incorrect email or password")

        # Transparently upgrade hash to Argon2id if needed
        if needs_rehash and _HAVE_ARGON2:
            try:
                new_pw = _hash_pw(password)
                with db.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute("UPDATE accounts SET pw = %s WHERE email = %s", (new_pw, email))
            except Exception:
                pass

        audit_logger.log_audit_event(
            category="AUTHENTICATION",
            action="LOGIN_SUCCESS",
            user_key=email
        )

        return self._issue(email)

    def _issue(self, email):
        token = secrets.token_urlsafe(32)  # High-entropy 256-bit token
        now = time.time()
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO auth_sessions (token, email, created, last) "
                    "VALUES (%s, %s, %s, %s)",
                    (token, email, now, now))
        return token, self.public_user(email)

    def session_user(self, token):
        """token -> user info; returns None if invalid or expired."""
        if not token:
            return None
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT email, created FROM auth_sessions WHERE token = %s",
                    (token,))
                row = cur.fetchone()
        if not row:
            return None
        email, created = row
        if time.time() - (created or 0) > _SESSION_TTL:
            self.logout(token)
            return None
        return self.public_user(email)

    def public_user(self, email):
        email = self._norm(email)
        if not email:
            return None
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT email, name, role FROM accounts WHERE email = %s",
                    (email,))
                row = cur.fetchone()
        if not row:
            return None
        user_info = {"email": row[0], "name": row[1], "role": row[2] or "user"}
        try:
            from privacy import children
            user_info["is_minor"] = not children.is_tracking_allowed(email)
        except Exception:
            user_info["is_minor"] = False
        return user_info

    def logout(self, token):
        if not token:
            return
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM auth_sessions WHERE token = %s", (token,))

    def verify(self, email, password):
        """Check an account's password (used to confirm irreversible actions like account deletion)."""
        email = self._norm(email)
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT pw FROM accounts WHERE email = %s", (email,))
                row = cur.fetchone()
        if not row:
            return False
        valid, _ = _verify_pw(password or "", row[0])
        return valid

    def delete(self, email):
        """Permanently remove an account and all its login sessions. Callers must delete the
        account's on-disk data (recordings, tags, settings, voiceprints...) separately."""
        email = self._norm(email)
        if not email:
            return
        email_hash = hashlib.sha256(email.encode("utf-8")).hexdigest()
        now = time.time()
        with db.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM auth_sessions WHERE email = %s", (email,))
                cur.execute("DELETE FROM accounts WHERE email = %s", (email,))
                try:
                    cur.execute(
                        "INSERT INTO deleted_emails (email_hash, deleted_at) VALUES (%s, %s) "
                        "ON CONFLICT (email_hash) DO UPDATE SET deleted_at = EXCLUDED.deleted_at",
                        (email_hash, now))
                except Exception:
                    cur.execute(
                        "INSERT INTO deleted_emails (email, deleted_at) VALUES (%s, %s) "
                        "ON CONFLICT (email) DO UPDATE SET deleted_at = EXCLUDED.deleted_at",
                        (email_hash, now))

        audit_logger.log_audit_event(
            category="DATA_DELETION",
            action="ACCOUNT_DELETED",
            user_key=email,
            details={"cooldown_hash": email_hash[:12] + "..."}
        )

    def cooldown_left(self, email):
        """Seconds left before a just-deleted email may register again (0 if none / expired)."""
        email = self._norm(email)
        if not email:
            return 0
        email_hash = hashlib.sha256(email.encode("utf-8")).hexdigest()
        row = None
        with db.connection() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute("SELECT deleted_at FROM deleted_emails WHERE email_hash = %s", (email_hash,))
                    row = cur.fetchone()
                except Exception:
                    pass
                if not row:
                    try:
                        cur.execute("SELECT deleted_at FROM deleted_emails WHERE email = %s", (email_hash,))
                        row = cur.fetchone()
                    except Exception:
                        pass
        if not row or not row[0]:
            return 0
        left = _DELETE_COOLDOWN - (time.time() - row[0])
        return left if left > 0 else 0

    @staticmethod
    def _fmt_left(secs):
        secs = int(secs)
        d, h = secs // 86400, (secs % 86400) // 3600
        if d and h:
            return f"{d} days {h} hours"
        if d:
            return f"{d} days"
        return f"{max(1, h)} hours"

    def cooldown_error(self, email):
        """Friendly error string if the email is still in its post-deletion cooldown, else None."""
        left = self.cooldown_left(email)
        if left <= 0:
            return None
        return f"This account was deleted and cannot be re-registered for 3 days (wait approx {self._fmt_left(left)})"
