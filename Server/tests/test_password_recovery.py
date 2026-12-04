from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.api import auth
from app.config import Settings, settings
from app.core.auth import _require_current_session
from app.core.security import verify_password
from app.core import password_recovery as recovery


def make_user():
    return SimpleNamespace(
        id=uuid4(),
        email="member@example.com",
        is_active=True,
        hashed_password="existing-password-hash",
        password_reset_digest=None,
        password_reset_requested_at=None,
        password_reset_expires_at=None,
        session_version=None,
    )


def mock_database(user):
    def lookup(query):
        digest = query.compile().params.get("password_reset_digest_1")
        found = user if digest is None or user.password_reset_digest == digest else None
        return Mock(scalar_one_or_none=Mock(return_value=found))

    return SimpleNamespace(execute=AsyncMock(side_effect=lookup), commit=AsyncMock())


@pytest.mark.asyncio
async def test_recovery_lifecycle(monkeypatch):
    user = make_user()
    db = mock_database(user)
    send_email = AsyncMock()

    @asynccontextmanager
    async def session_scope(*, commit_on_success):
        assert commit_on_success
        yield db
        await db.commit()

    monkeypatch.setattr(settings, "PASSWORD_RESET_ENABLED", True)
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://anfinity.example.com")
    monkeypatch.setattr(recovery, "async_session_scope", session_scope)
    monkeypatch.setattr(recovery, "send_security_email", send_email)
    monkeypatch.setattr(auth, "bind_db_user_context", Mock())
    monkeypatch.setattr(auth, "log_audit_event", AsyncMock())
    monkeypatch.setattr(auth, "send_security_email", send_email)

    tasks = BackgroundTasks()
    response = await auth.forgot_password(auth.ForgotPassword(email=user.email), tasks)
    assert "If" in response["message"]
    assert not send_email.called
    await tasks()
    assert db.commit.await_count == 1

    address, _, body = send_email.await_args.args
    link = urlsplit(body.splitlines()[2])
    token = parse_qs(link.fragment)["token"][0]
    assert address == user.email
    assert (link.scheme, link.netloc, link.path, link.query) == (
        "https", "anfinity.example.com", "/reset-password", "",
    )
    assert user.password_reset_digest == recovery.reset_token_digest(token)
    assert user.password_reset_expires_at > datetime.now(timezone.utc)

    await recovery.issue_password_reset(user.email)
    send_email.assert_awaited_once()

    tasks = BackgroundTasks()
    payload = auth.ResetPassword(token=token, new_password="NewPassword#123")
    await auth.reset_password(payload, tasks, db)
    assert verify_password(payload.new_password, user.hashed_password)
    assert user.password_reset_digest is None
    with pytest.raises(HTTPException) as expired_session:
        _require_current_session(user, {})
    assert expired_session.value.status_code == 401
    _require_current_session(user, {"session_version": user.session_version})
    await tasks()
    assert send_email.await_count == 2

    with pytest.raises(HTTPException) as replay:
        await auth.reset_password(payload, BackgroundTasks(), db)
    assert replay.value.status_code == 400


@pytest.mark.asyncio
async def test_expired_link_does_not_change_password(monkeypatch):
    monkeypatch.setattr(settings, "PASSWORD_RESET_ENABLED", True)
    user = make_user()
    token = "A" * 43
    user.password_reset_digest = recovery.reset_token_digest(token)
    user.password_reset_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db = mock_database(user)

    with pytest.raises(HTTPException) as expired:
        await auth.reset_password(
            auth.ResetPassword(token=token, new_password="NewPassword#123"), BackgroundTasks(), db,
        )

    assert expired.value.status_code == 400
    assert user.hashed_password == "existing-password-hash"
    db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_oauth_only_account_does_not_receive_reset_email(monkeypatch):
    user = make_user()
    user.hashed_password = None
    db = mock_database(user)
    send_email = AsyncMock()

    @asynccontextmanager
    async def session_scope(**kwargs):
        yield db

    monkeypatch.setattr(recovery, "async_session_scope", session_scope)
    monkeypatch.setattr(recovery, "send_security_email", send_email)

    await recovery.issue_password_reset(user.email)
    assert user.password_reset_digest is None
    send_email.assert_not_called()


def test_password_reset_configuration_requires_sender_and_trusted_origin():
    with pytest.raises(ValueError, match="requires a sender email"):
        Settings(PASSWORD_RESET_ENABLED=True, PASSWORD_RESET_EMAIL_FROM=None)
    with pytest.raises(ValueError, match="trusted HTTPS origin"):
        Settings(
            PASSWORD_RESET_ENABLED=True,
            PASSWORD_RESET_EMAIL_FROM="security@example.com",
            PASSWORD_RESET_RESEND_API_KEY="test-key",
            FRONTEND_URL="http://anfinity.example.com",
        )


@pytest.mark.asyncio
async def test_recovery_limiter_uses_ip_and_fixed_redis_window(monkeypatch):
    from app.middleware import rate_limit

    redis = SimpleNamespace(eval=AsyncMock(side_effect=[1, 5, 6]))
    monkeypatch.setattr(rate_limit.rate_limiter, "redis_client", redis)
    monkeypatch.setattr(rate_limit.rate_limiter, "use_redis", True)
    path = "/auth/forgot-password"
    assert await rate_limit.recovery_request_allowed("192.0.2.1", path) is True
    assert await rate_limit.recovery_request_allowed("192.0.2.1", path) is True
    assert await rate_limit.recovery_request_allowed("192.0.2.1", path) is False
    redis.eval.assert_awaited_with(
        rate_limit.RECOVERY_COUNTER_SCRIPT, 1,
        "rate_limit:recovery:/auth/forgot-password:192.0.2.1", 60,
    )


@pytest.mark.asyncio
async def test_production_recovery_rate_limit_fails_closed(monkeypatch):
    from app.middleware import rate_limit

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(rate_limit.rate_limiter, "use_redis", False)
    assert await rate_limit.recovery_request_allowed("192.0.2.1", "/auth/reset-password") is None

    redis = SimpleNamespace(eval=AsyncMock(side_effect=ConnectionError("offline")))
    monkeypatch.setattr(rate_limit.rate_limiter, "redis_client", redis)
    monkeypatch.setattr(rate_limit.rate_limiter, "use_redis", True)
    assert await rate_limit.recovery_request_allowed("192.0.2.1", "/auth/reset-password") is None
