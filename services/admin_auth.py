"""Minimal admin auth policy for the local Streamlit V2 console."""
from __future__ import annotations

import hashlib
import hmac
import os
import time

MAX_ATTEMPTS = 5
LOCK_SECONDS = 60


def admin_password(secrets=None):
    """Allow Streamlit Cloud secrets or environment without exposing the password."""
    configured = os.getenv("TOUR_ADMIN_PASSWORD", "")
    if configured:
        return configured
    if secrets is not None:
        try:
            return str(secrets.get("TOUR_ADMIN_PASSWORD", "") or "")
        except (KeyError, AttributeError, OSError):
            return ""
    return ""


def password_version(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def is_authenticated(state, configured):
    if not configured:
        return False
    saved = str(state.get("v2_admin_password_version", ""))
    return hmac.compare_digest(saved, password_version(configured))


def remaining_lock_seconds(state, now=None):
    now = time.monotonic() if now is None else now
    unlock = float(state.get("v2_admin_unlock_at", 0))
    if unlock <= now:
        state.pop("v2_admin_unlock_at", None)
        return 0
    return max(1, int(unlock - now + 0.999))


def attempt_login(state, entered, configured, *, now=None):
    """Return (ok, reason), never persist the submitted password."""
    now = time.monotonic() if now is None else now
    if not configured:
        return False, "not_configured"
    if remaining_lock_seconds(state, now):
        return False, "locked"
    if hmac.compare_digest(str(entered).encode("utf-8"), configured.encode("utf-8")):
        state["v2_admin_password_version"] = password_version(configured)
        state["v2_admin_failures"] = 0
        state.pop("v2_admin_unlock_at", None)
        return True, "ok"
    failures = int(state.get("v2_admin_failures", 0)) + 1
    if failures >= MAX_ATTEMPTS:
        state["v2_admin_failures"] = 0
        state["v2_admin_unlock_at"] = now + LOCK_SECONDS
        return False, "locked"
    state["v2_admin_failures"] = failures
    return False, "invalid"


def logout(state):
    state.pop("v2_admin_password_version", None)
