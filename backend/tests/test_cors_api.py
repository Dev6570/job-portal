"""
CORS behaviour through the real app (TestClient -> CORSMiddleware), plus the
CORS_ORIGINS setting's validation.

No database is touched and nothing is written: only GET and OPTIONS requests are
made, and AuditLogMiddleware records POST, PATCH and DELETE only.

The tests read the configured origin list from `settings` instead of assuming
the default, so they still hold when a developer has set CORS_ORIGINS in .env.
"""
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings, settings
from app.main import app

client = TestClient(app)

FOREIGN_ORIGIN = "https://not-allowed.example.org"


def _make_settings(**overrides):
    """A Settings object that ignores .env and the real environment for its own fields."""
    values = {"database_url": "postgresql://x/x", "jwt_secret": "test-secret"}
    values.update(overrides)
    return Settings(_env_file=None, **values)


# ---------------------------------------------------------------- the setting

def test_setting_defaults_to_the_local_vite_origin():
    assert _make_settings().cors_origin_list == ["http://localhost:5173"]


def test_setting_accepts_several_origins_and_cleans_them():
    cfg = _make_settings(cors_origins=" https://app.example.com , HTTPS://admin.example.com:443 ")
    assert cfg.cors_origin_list == ["https://app.example.com", "https://admin.example.com"]


@pytest.mark.parametrize(
    "bad",
    ["*", "", "https://app.example.com/", "app.example.com", "https://ok.example.com,*"],
)
def test_setting_refuses_values_that_could_never_work_or_are_unsafe(bad):
    # pydantic's ValidationError is a ValueError, and its text carries our message.
    with pytest.raises(ValidationError) as info:
        _make_settings(cors_origins=bad)
    assert "cors_origins" in str(info.value)


# ---------------------------------------------------------- real HTTP behaviour

def test_the_app_is_using_the_validated_origin_list():
    assert settings.cors_origin_list, "at least one origin must be configured"
    assert "*" not in settings.cors_origin_list


def test_an_allowed_origin_gets_the_cors_headers():
    origin = settings.cors_origin_list[0]
    resp = client.get("/health", headers={"Origin": origin})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    assert resp.headers.get("access-control-allow-credentials") == "true"


def test_a_foreign_origin_gets_no_cors_headers():
    assert FOREIGN_ORIGIN not in settings.cors_origin_list
    resp = client.get("/health", headers={"Origin": FOREIGN_ORIGIN})
    # The request itself is served (CORS is enforced by the browser), but the
    # browser is never told it may read the answer.
    assert resp.status_code == 200
    assert "access-control-allow-origin" not in resp.headers


def test_a_request_without_an_origin_header_is_unaffected():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert "access-control-allow-origin" not in resp.headers


def test_preflight_from_an_allowed_origin_is_approved():
    origin = settings.cors_origin_list[0]
    resp = client.options(
        "/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin


def test_preflight_from_a_foreign_origin_is_refused():
    resp = client.options(
        "/auth/login",
        headers={"Origin": FOREIGN_ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert resp.status_code == 400
    assert "access-control-allow-origin" not in resp.headers
