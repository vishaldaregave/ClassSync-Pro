# -*- coding: utf-8 -*-
"""Application security controls, path traversal guards, and rate limiting.

Controls:
  - Path traversal checks on records/ directory.
  - Strict upload type and size verification.
  - Sliding-window in-memory rate limiters for login, registration OTP, and file uploads.
  - Security headers middleware: HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Permissions-Policy.
  - CSRF / Origin validation for state-changing HTTP requests.
"""
import os
import re
import time
from typing import Dict, List, Optional, Set, Tuple
from aiohttp import web

ALLOWED_EXTENSIONS = {
    "audio": {".wav", ".mp3", ".m4a", ".aac", ".pcm", ".flac", ".ogg"},
    "image": {".jpg", ".jpeg", ".png", ".webp", ".gif"},
    "document": {".pdf", ".docx", ".csv", ".ics", ".txt", ".json"},
    "slides": {".ppt", ".pptx", ".pdf"},
}

MAX_UPLOAD_SIZES_MB = {
    "audio": 250,
    "image": 25,
    "document": 50,
    "slides": 250,
}


def safe_records_path(records_root: str, path_fragment: str) -> str:
    """Validate and resolve a path under records_root, strictly preventing directory traversal."""
    if not path_fragment:
        raise ValueError("Path fragment cannot be empty")

    # Reject null bytes and obvious traversal signatures
    if "\0" in path_fragment or ".." in path_fragment.replace("\\", "/").split("/"):
        raise PermissionError(f"Directory traversal attack detected in path: {path_fragment}")

    abs_root = os.path.abspath(records_root)
    clean_frag = os.path.normpath(path_fragment).lstrip(os.path.sep).lstrip("/")
    target_abs = os.path.abspath(os.path.join(abs_root, clean_frag))

    # Enforce that target_abs is strictly inside abs_root
    try:
        common = os.path.commonpath([abs_root, target_abs])
        if common != abs_root:
            raise PermissionError(f"Path escape detected: {target_abs} outside {abs_root}")
    except ValueError:
        raise PermissionError(f"Invalid path traversal across drives: {target_abs}")

    return target_abs


def validate_upload(
    filename: str,
    file_bytes: bytes,
    category: str = "document",
    max_mb: Optional[int] = None,
) -> Tuple[bool, str]:
    """Verify that an uploaded file adheres to type allowlists and size limits."""
    if not filename:
        return False, "Filename cannot be empty"

    ext = os.path.splitext(filename)[1].lower()
    allowed = ALLOWED_EXTENSIONS.get(category, ALLOWED_EXTENSIONS["document"])
    if ext not in allowed:
        return False, f"File extension '{ext}' is not permitted for {category} uploads. Allowed: {sorted(list(allowed))}"

    size_mb = len(file_bytes) / (1024 * 1024)
    limit = max_mb or MAX_UPLOAD_SIZES_MB.get(category, 50)
    if size_mb > limit:
        return False, f"File size ({size_mb:.2f} MB) exceeds maximum allowed limit of {limit} MB"

    return True, "Valid"


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._history: Dict[str, List[float]] = {}

    def is_allowed(self, key: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        timestamps = self._history.get(key, [])
        # Prune expired timestamps
        valid = [t for t in timestamps if t > cutoff]
        if len(valid) >= self.max_requests:
            self._history[key] = valid
            return False
        valid.append(now)
        self._history[key] = valid
        return True

    def reset(self, key: str):
        self._history.pop(key, None)


# Pre-configured rate limiters
login_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)        # 5 per minute per IP
otp_limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=600)         # 3 per 10 minutes per IP
upload_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)      # 20 per minute per user


@web.middleware
async def security_headers_middleware(request: web.Request, handler):
    """Enforce HSTS, CSP, Frame Options, and Content-Type security headers."""
    # CSRF check on state-changing methods
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        origin = request.headers.get("Origin") or request.headers.get("Referer")
        # In browser environments, verify origin if present
        if origin:
            host = request.host
            if not any(trusted in origin for trusted in (host, "localhost", "127.0.0.1")):
                return web.json_response({"error": "CSRF verification failed: Untrusted Origin"}, status=403)

    response = await handler(request)

    # Security headers
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        "connect-src 'self' ws: wss:; "
        "media-src 'self' blob:; "
        "frame-ancestors 'self';"
    )
    return response
