import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

REDACTED = "[REDACTED]"
MAX_DIAGNOSTIC_MESSAGE_CHARS = 500
MAX_DIAGNOSTIC_URL_CHARS = 1_000

_SENSITIVE_QUERY_KEYS = {
    "accesskey",
    "accesstoken",
    "apikey",
    "authorization",
    "auth",
    "authtoken",
    "clientsecret",
    "credential",
    "googlesignature",
    "idtoken",
    "jwt",
    "key",
    "keypairid",
    "oauthcode",
    "password",
    "passwd",
    "policy",
    "privatekey",
    "pwd",
    "refreshtoken",
    "secret",
    "session",
    "sessionid",
    "sig",
    "signature",
    "token",
    "xamzcredential",
    "xamzsecuritytoken",
    "xamzsignature",
}
_SENSITIVE_KEY_SUFFIXES = (
    "accesstoken",
    "apikey",
    "auth",
    "authtoken",
    "clientsecret",
    "credential",
    "password",
    "privatekey",
    "refreshtoken",
    "secret",
    "signature",
    "token",
)
_URL_PATTERN = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_AUTHORIZATION_SCHEME_PATTERN = re.compile(
    r"(?i)\bauthorization(\s*[:=]\s*)(?:basic|bearer)\s+"
    r"[A-Za-z0-9._~+/=-]+"
)
_CREDENTIAL_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b("
    r"api[_-]?key|access[_-]?token|refresh[_-]?token|auth(?:orization)?|"
    r"client[_-]?secret|password|passwd|private[_-]?key|secret|signature|token"
    r")(\s*[:=]\s*)([^\s,;]+)"
)
_KNOWN_SECRET_PATTERNS = (
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
)


def _normalized_query_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", key.lower())


def _is_sensitive_query_key(key: str) -> bool:
    normalized = _normalized_query_key(key)
    return normalized in _SENSITIVE_QUERY_KEYS or any(normalized.endswith(suffix) for suffix in _SENSITIVE_KEY_SUFFIXES)


def _netloc_without_userinfo(value: str) -> str | None:
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        if not hostname:
            return None
        host = f"[{hostname}]" if ":" in hostname else hostname
        return f"{host}:{parsed.port}" if parsed.port is not None else host
    except ValueError:
        return None


def _redact_known_secrets(value: str) -> str:
    redacted = _AUTHORIZATION_SCHEME_PATTERN.sub(
        lambda match: f"Authorization{match.group(1)}{REDACTED}",
        value,
    )
    redacted = _BEARER_PATTERN.sub(f"Bearer {REDACTED}", redacted)
    redacted = _CREDENTIAL_ASSIGNMENT_PATTERN.sub(
        lambda match: f"{match.group(1)}{match.group(2)}{REDACTED}",
        redacted,
    )
    for pattern in _KNOWN_SECRET_PATTERNS:
        redacted = pattern.sub(REDACTED, redacted)
    return redacted


def sanitize_url_for_persistence(value: str) -> str:
    """Remove fragments and credential-bearing query parameters before storage."""
    parsed = urlsplit(value.strip())
    safe_query = urlencode(
        [
            (key, query_value)
            for key, query_value in parse_qsl(
                parsed.query,
                keep_blank_values=True,
            )
            if not _is_sensitive_query_key(key)
        ]
    )
    return urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            safe_query,
            "",
        )
    )


def sanitize_url_for_diagnostics(value: object) -> str | None:
    """Keep URL location context while removing all credential-bearing values."""
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return "invalid_url"
    if parsed.scheme.lower() not in {"http", "https"}:
        return "invalid_url"
    netloc = _netloc_without_userinfo(raw)
    if netloc is None:
        return "invalid_url"
    query = urlencode([(key[:80], REDACTED) for key, _ in parse_qsl(parsed.query, keep_blank_values=True)[:20]])
    safe = urlunsplit(
        (
            parsed.scheme.lower(),
            netloc.lower(),
            _redact_known_secrets(parsed.path[:500]),
            query,
            "",
        )
    )
    return safe[:MAX_DIAGNOSTIC_URL_CHARS]


def sanitize_diagnostic_message(value: object) -> str | None:
    """Bound an operator-facing message and redact URLs and common secrets."""
    if not isinstance(value, str) or not value.strip():
        return None

    def replace_url(match: re.Match[str]) -> str:
        return sanitize_url_for_diagnostics(match.group(0)) or "invalid_url"

    redacted = _URL_PATTERN.sub(replace_url, value.strip())
    redacted = _redact_known_secrets(redacted)
    return redacted[:MAX_DIAGNOSTIC_MESSAGE_CHARS]


def exception_category(exc: Exception, *, operation: str) -> str:
    """Return a stable diagnostic category without persisting exception text."""
    return f"{operation}:{type(exc).__name__}"
