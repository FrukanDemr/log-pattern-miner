"""Small, dependency-free masking helpers for common log tokens."""

from __future__ import annotations

import ipaddress
import re

_UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_ISO_TIMESTAMP_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b",
    re.IGNORECASE,
)
_APACHE_TIMESTAMP_RE = re.compile(
    r"\b\d{1,2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2}(?:\s+[+-]\d{4})?\b"
)
_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_TIME_RE = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d:[0-5]\d(?:[.,]\d+)?\b")
_DYNAMIC_FIELD_RE = re.compile(
    r"\b(request[_-]?id|trace[_-]?id|span[_-]?id|session[_-]?id|correlation[_-]?id|"
    r"transaction[_-]?id|user[_-]?id|container[_-]?id|pid|tid)\s*([=:])\s*([^\s,;]+)",
    re.IGNORECASE,
)
_IPV4_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
_IPV6_RE = re.compile(
    r"(?<![0-9A-Fa-f:])(?:\[[0-9A-Fa-f:.]+\]|(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?![0-9A-Fa-f:])"
)
_HEX_ID_RE = re.compile(r"\b(?:0x)?[A-Fa-f0-9]{12,}\b")
_LONG_NUMBER_RE = re.compile(r"\b\d{6,}\b")


def _mask_valid_ip(match: re.Match[str]) -> str:
    original = match.group(0)
    candidate = original.strip("[]")
    try:
        ipaddress.ip_address(candidate)
    except ValueError:
        return original
    return "<IP>"


def mask_dynamic(line: str) -> str:
    """Return a whitespace-preserving line with common volatile values masked.

    This is deliberately heuristic. It does not parse every vendor-specific log
    grammar; callers should treat its output as a grouping aid, not redaction for
    arbitrary secrets.
    """
    text = line.rstrip("\r\n")
    text = _DYNAMIC_FIELD_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}<ID>", text)
    text = _EMAIL_RE.sub("<EMAIL>", text)
    text = _UUID_RE.sub("<UUID>", text)
    text = _ISO_TIMESTAMP_RE.sub("<TIMESTAMP>", text)
    text = _APACHE_TIMESTAMP_RE.sub("<TIMESTAMP>", text)
    text = _DATE_RE.sub("<DATE>", text)
    text = _TIME_RE.sub("<TIME>", text)
    text = _IPV4_RE.sub(_mask_valid_ip, text)
    text = _IPV6_RE.sub(_mask_valid_ip, text)
    text = _HEX_ID_RE.sub("<HEX_ID>", text)
    text = _LONG_NUMBER_RE.sub("<NUM>", text)
    return text


def normalize_tokens(line: str) -> list[str]:
    """Mask volatile values, then split a line into whitespace-separated tokens."""
    masked = mask_dynamic(line)
    tokens = masked.split()
    return tokens if tokens else ["<EMPTY>"]
