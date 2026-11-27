"""Security helpers: password hashing, CSRF, rate limit, SSRF, safe math."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import time
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

# --- Password hashing (PBKDF2-SHA256, stdlib) ---

_HASH_PREFIX = "pbkdf2_sha256"


def hash_password(password: str, iterations: int = 200_000) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"{_HASH_PREFIX}${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Accept pbkdf2 hashes, or legacy plaintext during migration."""
    if not stored:
        return False
    if stored.startswith(_HASH_PREFIX + "$"):
        try:
            _, iters_s, salt, digest = stored.split("$", 3)
            iterations = int(iters_s)
            dk = hashlib.pbkdf2_hmac(
                "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
            )
            return hmac.compare_digest(dk.hex(), digest)
        except Exception:
            return False
    # Legacy plaintext compare (constant-time-ish)
    return hmac.compare_digest(password, stored)


def parse_auth_users(raw: str) -> Dict[str, str]:
    """user:pass or user:pbkdf2_sha256$... pairs."""
    users: Dict[str, str] = {}
    for part in (raw or "").split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        # split only on first colon so hashed passwords keep internal colons... 
        # actually our hash uses $ not :
        u, p = part.split(":", 1)
        users[u.strip()] = p.strip()
    return users


# --- Session secret ---

def ensure_session_secret(current: str) -> str:
    weak = {"", "apex-council-change-me", "change-me", "secret", "changeme"}
    if (current or "").strip() in weak:
        # Persist a generated secret so restarts stay stable in one deploy dir
        path = Path("data/.session_secret")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            val = path.read_text().strip()
            if val:
                return val
        val = secrets.token_hex(32)
        path.write_text(val)
        return val
    return current


# --- CSRF ---

def csrf_token(session_secret: str, session_id: str) -> str:
    msg = f"csrf:{session_id}".encode()
    key = session_secret.encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()[:40]


def csrf_ok(session_secret: str, session_id: str, token: str) -> bool:
    if not token or not session_id:
        return False
    expected = csrf_token(session_secret, session_id)
    return hmac.compare_digest(expected, token)


# --- Rate limiting (in-process) ---

_RATE: Dict[str, list] = {}


def rate_limit(key: str, limit: int = 10, window_sec: int = 60) -> Tuple[bool, str]:
    now = time.time()
    bucket = _RATE.setdefault(key, [])
    _RATE[key] = [t for t in bucket if now - t < window_sec]
    if len(_RATE[key]) >= limit:
        return False, f"Rate limit exceeded ({limit}/{window_sec}s). Try again shortly."
    _RATE[key].append(now)
    return True, ""


# --- SSRF protection ---

_BLOCKED_HOSTS = {
    "localhost",
    "metadata.google.internal",
    "metadata",
}


def is_safe_url(url: str) -> Tuple[bool, str]:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Invalid URL"
    if parsed.scheme not in ("http", "https"):
        return False, "Only http/https allowed"
    host = (parsed.hostname or "").lower()
    if not host:
        return False, "Missing host"
    if host in _BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return False, f"Blocked host: {host}"
    # Block literal IPs in private/link-local/metadata ranges
    try:
        ip = ipaddress.ip_address(host)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.version == 4 and str(ip).startswith("169.254.")
        ):
            return False, f"Blocked IP range: {ip}"
    except ValueError:
        # hostname — block obvious internal names
        if host.startswith("10.") or host.endswith(".localhost"):
            return False, f"Blocked host: {host}"
    return True, ""


# --- Safe calculator (no eval) ---

_SAFE_EXPR = re.compile(r"^[0-9\.\s\+\-\*\/\%\(\)\,]+$")


def safe_calculate(expression: str) -> str:
    expr = (expression or "").strip()
    if not expr:
        return "Empty expression"
    if len(expr) > 200:
        return "Expression too long"
    if not _SAFE_EXPR.match(expr):
        return "Only numbers and + - * / % ( ) allowed"
    # Disallow consecutive operators abuse lightly; use ast
    import ast
    import operator as op

    ops = {
        ast.Add: op.add,
        ast.Sub: op.sub,
        ast.Mult: op.mul,
        ast.Div: op.truediv,
        ast.Mod: op.mod,
        ast.USub: op.neg,
        ast.UAdd: op.pos,
        ast.Pow: op.pow,
    }

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Num):  # py3.7 compat
            return node.n
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                raise ZeroDivisionError("division by zero")
            # block huge exponents
            if isinstance(node.op, ast.Pow) and (right > 20 or right < 0):
                raise ValueError("exponent out of range")
            return ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return ops[type(node.op)](_eval(node.operand))
        raise ValueError("Unsupported expression")

    try:
        tree = ast.parse(expr, mode="eval")
        # Reject attributes/calls/names
        for n in ast.walk(tree):
            if isinstance(n, (ast.Call, ast.Attribute, ast.Name, ast.Subscript)):
                return "Unsupported expression"
        result = _eval(tree)
        return str(result)
    except Exception as e:
        return f"Calculate error: {e}"
