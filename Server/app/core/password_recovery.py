"""Issue account recovery links and deliver security emails."""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from sqlalchemy import select

from app.config import settings
from app.database.models import User
from app.database.session import async_session_scope

logger = logging.getLogger(__name__)
RESEND_EMAILS_URL = "https://api.resend.com/emails"
RESET_REQUEST_COOLDOWN = timedelta(minutes=1)


def reset_token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


async def send_security_email(recipient: str, subject: str, message: str) -> None:
    api_key = settings.PASSWORD_RESET_RESEND_API_KEY
    if not api_key:
        return
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                RESEND_EMAILS_URL,
                headers={"Authorization": f"Bearer {api_key.get_secret_value().strip()}"},
                json={
                    "from": settings.PASSWORD_RESET_EMAIL_FROM,
                    "to": [recipient],
                    "subject": subject,
                    "text": message,
                },
            )
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.warning("Security email rejected by provider (HTTP %s)", exc.response.status_code)
    except httpx.RequestError:
        logger.warning("Security email provider request failed")


async def issue_password_reset(email: str) -> None:
    """Handle account lookup and delivery after the public response."""
    token = secrets.token_urlsafe(32)
    try:
        async with async_session_scope(commit_on_success=True) as db:
            result = await db.execute(select(User).where(User.email == email).with_for_update())
            user = result.scalar_one_or_none()
            if user is None or not user.is_active or not user.hashed_password:
                return
            now = datetime.now(timezone.utc)
            if (
                user.password_reset_requested_at
                and now - user.password_reset_requested_at < RESET_REQUEST_COOLDOWN
            ):
                return
            user.password_reset_digest = reset_token_digest(token)
            user.password_reset_requested_at = now
            user.password_reset_expires_at = now + timedelta(minutes=settings.PASSWORD_RESET_TTL_MINUTES)
            recipient = user.email
    except Exception:
        logger.error("Could not store password recovery request")
        return

    fragment = urlencode({"token": token})
    url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password#{fragment}"
    await send_security_email(
        recipient,
        "Reset your Anfinity password",
        f"Open this link to reset your Anfinity password:\n\n{url}\n\n"
        f"The link expires in {settings.PASSWORD_RESET_TTL_MINUTES} minutes. "
        "If you did not request a password reset, you can ignore this email.",
    )
