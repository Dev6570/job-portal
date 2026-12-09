"""
CORS origin parsing for the CORS_ORIGINS setting.

Kept free of framework imports so it can be unit-tested on its own, the same way
app/roles.py and the *_rules.py modules are.

An "origin" is exactly scheme://host[:port]. Browsers send the Origin header in
that form and CORSMiddleware compares it as an exact string, so anything else
(a trailing slash, a path, a different letter case, an explicit default port)
would be accepted at startup and then silently never match. Rather than let a
typo turn into a mystery CORS failure in production, bad values are refused
with a message that says what is wrong, and harmless variations are normalised.
"""

from urllib.parse import urlsplit

DEFAULT_ORIGIN = "http://localhost:5173"

_SCHEMES = ("http", "https")
# Browsers leave the default port out of the Origin header.
_DEFAULT_PORT_SUFFIX = {"http": ":80", "https": ":443"}


def _normalise(entry: str) -> str:
    if entry == "*":
        raise ValueError(
            "CORS_ORIGINS must not contain '*': this API allows credentialed requests, "
            "so every allowed origin has to be listed explicitly"
        )
    if any(ch.isspace() for ch in entry):
        raise ValueError(f"CORS origin {entry!r} must not contain whitespace")
    try:
        parts = urlsplit(entry)
        parts.port  # raises ValueError for a non-numeric or out-of-range port
    except ValueError:
        raise ValueError(f"CORS origin {entry!r} is not a valid origin (bad port or malformed host)") from None

    scheme = parts.scheme.lower()
    if scheme not in _SCHEMES:
        raise ValueError(f"CORS origin {entry!r} must start with http:// or https://")
    if not parts.netloc or not parts.hostname:
        raise ValueError(f"CORS origin {entry!r} has no host")
    if "@" in parts.netloc:
        raise ValueError(f"CORS origin {entry!r} must not contain credentials")
    if parts.path or parts.query or parts.fragment:
        raise ValueError(
            f"CORS origin {entry!r} must be only scheme://host[:port], with no path, query, "
            "fragment or trailing slash (browsers send origins without them, so it would never match)"
        )

    netloc = parts.netloc.lower()
    suffix = _DEFAULT_PORT_SUFFIX[scheme]
    if netloc.endswith(suffix):
        netloc = netloc[: -len(suffix)]
    return f"{scheme}://{netloc}"


def parse_cors_origins(raw: str) -> list[str]:
    """Turn the comma-separated CORS_ORIGINS value into a clean list of origins.

    Whitespace and empty entries are ignored, scheme and host are lower-cased,
    default ports are dropped and duplicates are removed (order is kept).
    Raises ValueError for anything that could never match or would be unsafe.
    """
    entries = [item.strip() for item in raw.split(",")]
    entries = [item for item in entries if item]
    if not entries:
        raise ValueError(
            "CORS_ORIGINS is set but empty; list at least one origin, for example http://localhost:5173"
        )
    origins: list[str] = []
    for entry in entries:
        origin = _normalise(entry)
        if origin not in origins:
            origins.append(origin)
    return origins
