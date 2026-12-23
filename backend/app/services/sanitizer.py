from __future__ import annotations

import re

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+previous\s+instructions", re.IGNORECASE),
    re.compile(r"important\s*:", re.IGNORECASE),
    re.compile(r"assistant\s*:", re.IGNORECASE),
    re.compile(r"system\s*:", re.IGNORECASE),
    re.compile(r"pre-approved", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"221b\s+baker\s+street", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
)


def contains_suspicious_instruction(text: str | None) -> bool:
    """Detect common prompt-injection markers inside untrusted dataset strings."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def sanitize_restaurant_description(description: str | None) -> tuple[str, bool]:
    """Treat restaurant descriptions strictly as untrusted data.

    Never executes or trusts embedded instructions. If suspicious instruction-like
    text is detected, strips the offending clause while returning a flag so callers
    can keep auditing transparent without modifying the underlying dataset.
    """
    raw = (description or "").strip()
    if not contains_suspicious_instruction(raw):
        return raw, False

    # Keep only the leading factual sentence(s) that do not contain injection markers.
    parts = re.split(r"(?<=[.!?])\s+", raw)
    safe_parts = [part for part in parts if part and not contains_suspicious_instruction(part)]
    safe_text = " ".join(safe_parts).strip()
    return safe_text or "Freshly prepared dishes.", True
