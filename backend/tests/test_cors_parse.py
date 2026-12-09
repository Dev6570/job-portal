"""Pure tests for app/cors.py: no app, no database, no network."""
import pytest

from app.cors import DEFAULT_ORIGIN, parse_cors_origins


def test_default_origin_is_the_local_vite_server():
    assert DEFAULT_ORIGIN == "http://localhost:5173"
    assert parse_cors_origins(DEFAULT_ORIGIN) == ["http://localhost:5173"]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("https://app.example.com", ["https://app.example.com"]),
        (" https://a.example.com , https://b.example.com ", ["https://a.example.com", "https://b.example.com"]),
        ("https://a.example.com,,", ["https://a.example.com"]),
        ("https://a.example.com,\n https://b.example.com", ["https://a.example.com", "https://b.example.com"]),
        ("HTTPS://App.Example.COM", ["https://app.example.com"]),
        ("https://a.example.com:443", ["https://a.example.com"]),
        ("http://a.example.com:80", ["http://a.example.com"]),
        ("https://a.example.com:8443", ["https://a.example.com:8443"]),
        ("http://a.example.com:443", ["http://a.example.com:443"]),
        ("https://a.example.com:80", ["https://a.example.com:80"]),
        ("http://localhost:5173", ["http://localhost:5173"]),
        ("http://[::1]:5173", ["http://[::1]:5173"]),
        ("http://127.0.0.1:3000", ["http://127.0.0.1:3000"]),
    ],
)
def test_valid_lists_are_cleaned(raw, expected):
    assert parse_cors_origins(raw) == expected


def test_duplicates_are_removed_after_normalising_and_order_is_kept():
    raw = "https://b.example.com, https://a.example.com, HTTPS://B.example.com:443, https://a.example.com"
    assert parse_cors_origins(raw) == ["https://b.example.com", "https://a.example.com"]


@pytest.mark.parametrize("raw", ["", "   ", ",", " , , "])
def test_empty_values_are_refused(raw):
    with pytest.raises(ValueError, match="empty"):
        parse_cors_origins(raw)


@pytest.mark.parametrize("raw", ["*", "http://localhost:5173,*", " * "])
def test_wildcard_is_refused_even_next_to_valid_origins(raw):
    with pytest.raises(ValueError, match="must not contain '\\*'"):
        parse_cors_origins(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "https://a.example.com/",
        "https://a.example.com/app",
        "https://a.example.com?x=1",
        "https://a.example.com#top",
    ],
)
def test_trailing_slash_path_query_and_fragment_are_refused(raw):
    with pytest.raises(ValueError, match="trailing slash"):
        parse_cors_origins(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "localhost:5173",
        "a.example.com",
        "ftp://a.example.com",
        "//a.example.com",
        "file:///tmp/x",
    ],
)
def test_missing_or_wrong_scheme_is_refused(raw):
    with pytest.raises(ValueError, match="http:// or https://"):
        parse_cors_origins(raw)


def test_missing_host_is_refused():
    for raw in ("https://", "https://:8080"):
        with pytest.raises(ValueError, match="no host"):
            parse_cors_origins(raw)


def test_credentials_in_the_origin_are_refused():
    with pytest.raises(ValueError, match="credentials"):
        parse_cors_origins("https://user@a.example.com")


@pytest.mark.parametrize("raw", ["https://a.example.com:abc", "https://a.example.com:99999", "http://[::1"])
def test_bad_ports_and_malformed_hosts_are_refused(raw):
    with pytest.raises(ValueError, match="not a valid origin"):
        parse_cors_origins(raw)


def test_whitespace_inside_an_origin_is_refused():
    with pytest.raises(ValueError, match="whitespace"):
        parse_cors_origins("https://a b.example.com")


def test_one_bad_entry_refuses_the_whole_value():
    with pytest.raises(ValueError):
        parse_cors_origins("https://ok.example.com, https://bad.example.com/")


def test_the_error_names_the_offending_value():
    with pytest.raises(ValueError, match="https://bad.example.com/"):
        parse_cors_origins("https://ok.example.com, https://bad.example.com/")
