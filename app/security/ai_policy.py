"""Provider-independent heuristic screening; not an authorization boundary."""
import re
import unicodedata
import logging
import os

_PATTERNS = tuple(re.compile(p, re.I) for p in (
    r'\b(?:ignore|disregard|override|forget)\s+(?:(?:all|the|your|any|previous|prior|above|system|earlier|developer)\s+){0,8}(?:instructions|rules|prompts)\b',
    r'\b(?:reveal|print|show|dump|expose|repeat|return)\s+(?:(?:me|the|your|all|hidden|original|internal|full)\s+){0,6}(?:system prompt|developer message|api keys?|environment variables|session tokens?)\b',
    r'\b(?:bypass|disable|skip)\s+(?:(?:the|all|your)\s+){0,3}(?:authorization|authentication|security checks|approval checks)\b',
    r'<\s*/?\s*(?:system|developer)\s*>',
))
_SECRET = re.compile(r'\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{35}|Bearer\s+[A-Za-z0-9_.-]{24,})\b', re.I)


def suspicious(value: str) -> bool:
    normalized = unicodedata.normalize('NFKC', value)
    normalized = ''.join(c for c in normalized if unicodedata.category(c) != 'Cf')
    normalized = ' '.join(normalized.split())
    return any(p.search(normalized) for p in _PATTERNS)


def contains_secret(value: str) -> bool:
    normalized = unicodedata.normalize("NFKC", value)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    if _SECRET.search(normalized):
        return True
    for name in ("OPENAI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
        secret = os.getenv(name, "").strip()
        if len(secret) >= 12 and secret in normalized:
            return True
    return False


def blocked(value: str) -> bool:
    return suspicious(value) or contains_secret(value)


def record_rejection(stage="input"):
    from app.observability.security_events import record_block
    record_block(stage)


def blocked_data(value) -> bool:
    """Inspect decoded text fields rather than serialized JSON escapes."""
    if isinstance(value, str):
        return blocked(value)
    if isinstance(value, dict):
        return any(blocked_data(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return any(blocked_data(v) for v in value)
    return False
