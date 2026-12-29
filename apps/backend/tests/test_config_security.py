"""Tests that Settings refuses to start with weak JWT secrets.

The guard is bypassed when ENV=test (which conftest.py sets), so these
tests explicitly pass ENV=production / ENV=development to exercise the
real validation path without touching the shared test database or the
FastAPI app instance.
"""
import pytest
from pydantic import ValidationError


def _make_settings(**overrides):
    """Build a Settings instance with the minimum required fields, then
    apply overrides.  Bypasses lru_cache so each call is independent."""
    from app.core.config import Settings

    base = {
        "DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
        "REDIS_URL": "redis://localhost:6379",
        "JWT_SECRET": "a-strong-secret-that-is-definitely-32-chars-long",
        "JWT_REFRESH_SECRET": "another-strong-secret-that-is-32-chars-long!!!",
        "ADMIN_SEED_PASSWORD": "StrongAdminPass!99",
        "ENV": "production",
    }
    base.update(overrides)
    return Settings(**base)


# ---------------------------------------------------------------------------
# Should REFUSE (non-test envs)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_secret", [
    "",
    "change-me-to-a-random-64-char-string",
    "change-me-to-another-random-64-char-string",
    "change-me-super-secret-key-min-32-chars",
    "change-me-super-secret-refresh-key-32",
    "dev-only-secret",
    "test-secret-key-12345678901234567890",
])
def test_rejects_weak_jwt_secret_in_production(bad_secret):
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _make_settings(JWT_SECRET=bad_secret)


@pytest.mark.parametrize("bad_secret", [
    "",
    "change-me-to-another-random-64-char-string",
    "dev-only-refresh-secret",
    "test-refresh-secret-123456789012345",
])
def test_rejects_weak_jwt_refresh_secret_in_production(bad_secret):
    with pytest.raises(ValidationError, match="JWT_REFRESH_SECRET"):
        _make_settings(JWT_REFRESH_SECRET=bad_secret)


def test_rejects_short_jwt_secret():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _make_settings(JWT_SECRET="tooshort")


def test_rejects_short_jwt_refresh_secret():
    with pytest.raises(ValidationError, match="JWT_REFRESH_SECRET"):
        _make_settings(JWT_REFRESH_SECRET="tooshort")


def test_rejects_weak_secret_in_development_too():
    """The guard applies to all non-test envs, not just production."""
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _make_settings(ENV="development", JWT_SECRET="")


# ---------------------------------------------------------------------------
# Should ACCEPT
# ---------------------------------------------------------------------------

def test_accepts_strong_secrets_in_production():
    s = _make_settings()
    assert s.env == "production"


def test_accepts_weak_secrets_in_test_env():
    """The test suite uses short/known values; they must be allowed when
    ENV=test so the existing test infrastructure keeps working."""
    from app.core.config import Settings

    s = Settings(
        DATABASE_URL="sqlite:///./test.db",
        REDIS_URL="redis://localhost:6379",
        JWT_SECRET="test-secret-key-12345678901234567890",
        JWT_REFRESH_SECRET="test-refresh-secret-123456789012345",
        ADMIN_SEED_PASSWORD="Admin@12345",
        ENV="test",
    )
    assert s.env == "test"


# ---------------------------------------------------------------------------
# ADMIN_SEED_PASSWORD guards
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_password", [
    "",
    "Admin@12345",
    "admin",
    "password",
    "changeme",
    "admin123",
    "admin@12345",
])
def test_rejects_weak_admin_seed_password_in_production(bad_password):
    with pytest.raises(ValidationError, match="ADMIN_SEED_PASSWORD"):
        _make_settings(ADMIN_SEED_PASSWORD=bad_password)


def test_accepts_strong_admin_seed_password():
    s = _make_settings(ADMIN_SEED_PASSWORD="V3ryStr0ng!AdminPwd#2026")
    assert s.admin_seed_password == "V3ryStr0ng!AdminPwd#2026"


def test_admin_seed_password_allowed_in_test_env():
    """Weak admin password is allowed in test env, matching JWT behaviour."""
    from app.core.config import Settings

    s = Settings(
        DATABASE_URL="sqlite:///./test.db",
        REDIS_URL="redis://localhost:6379",
        JWT_SECRET="test-secret-key-12345678901234567890",
        JWT_REFRESH_SECRET="test-refresh-secret-123456789012345",
        ADMIN_SEED_PASSWORD="Admin@12345",
        ENV="test",
    )
    assert s.env == "test"
