"""Telegram Mini App initData validation and signed API sessions."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import parse_qsl


class AuthenticationError(Exception):
    pass


@dataclass(frozen=True)
class TelegramUser:
    user_id: str
    first_name: str
    last_name: str | None
    username: str | None
    language_code: str | None


def validate_telegram_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age_seconds: int = 300,
    now: int | None = None,
) -> TelegramUser:
    pairs = parse_qsl(init_data, keep_blank_values=True)
    values = dict(pairs)
    received_hash = values.pop("hash", None)
    if not received_hash:
        raise AuthenticationError("Missing Telegram initData hash")

    data_check_string = "\n".join(
        f"{key}={value}"
        for key, value in sorted(values.items())
    )
    secret_key = hmac.new(
        b"WebAppData",
        bot_token.encode(),
        hashlib.sha256,
    ).digest()
    expected_hash = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(received_hash, expected_hash):
        raise AuthenticationError("Invalid Telegram initData signature")

    try:
        auth_date = int(values["auth_date"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Invalid Telegram auth_date") from exc
    current = now if now is not None else int(time.time())
    if auth_date > current or current - auth_date > max_age_seconds:
        raise AuthenticationError("Expired Telegram initData")

    try:
        raw_user = json.loads(values["user"])
        user_id = str(raw_user["id"])
    except (KeyError, json.JSONDecodeError, TypeError) as exc:
        raise AuthenticationError("Invalid Telegram user") from exc

    return TelegramUser(
        user_id=user_id,
        first_name=str(raw_user.get("first_name", "")),
        last_name=raw_user.get("last_name"),
        username=raw_user.get("username"),
        language_code=raw_user.get("language_code"),
    )


def verify_bot_token(token: str, expected_token: str) -> bool:
    """Constant-time check that a desktop client proved control of the bot.

    The Flutter desktop app authenticates by presenting the Telegram bot
    token; possession of the token is the credential. Only the configured
    bot token is accepted — a different (valid) bot token must not mint
    sessions for this JARVIS instance.
    """
    if not token or not expected_token:
        return False
    return hmac.compare_digest(token, expected_token)


class SessionManager:
    def __init__(
        self,
        secret: str,
        *,
        ttl_seconds: int = 86400,
        now=None,
        store=None,
    ):
        self.secret = secret.encode()
        self.ttl_seconds = ttl_seconds
        self._now = now or (lambda: datetime.now(timezone.utc))
        self.store = store

    def issue(self, user_id: str) -> str:
        now = self._now()
        payload = {
            "user_id": user_id,
            "iat": int(now.timestamp()),
            "exp": int(now.timestamp()) + self.ttl_seconds,
            "nonce": secrets.token_urlsafe(18),
        }
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
        encoded = base64.urlsafe_b64encode(raw).rstrip(b"=")
        signature = hmac.new(self.secret, encoded, hashlib.sha256).digest()
        signed = base64.urlsafe_b64encode(signature).rstrip(b"=")
        token = (encoded + b"." + signed).decode()
        if self.store:
            self.store.save(token, user_id, payload["exp"])
        return token

    def verify(self, token: str) -> str:
        try:
            encoded, signed = token.encode().split(b".", 1)
            signature = base64.urlsafe_b64decode(
                signed + b"=" * (-len(signed) % 4)
            )
            expected = hmac.new(self.secret, encoded, hashlib.sha256).digest()
            if not hmac.compare_digest(signature, expected):
                raise AuthenticationError("Invalid session signature")
            raw = base64.urlsafe_b64decode(
                encoded + b"=" * (-len(encoded) % 4)
            )
            payload = json.loads(raw)
            if int(payload["exp"]) <= int(self._now().timestamp()):
                raise AuthenticationError("Expired session")
            if self.store and not self.store.exists(
                token,
                int(self._now().timestamp()),
            ):
                raise AuthenticationError("Revoked session")
            return str(payload["user_id"])
        except AuthenticationError:
            raise
        except Exception as exc:
            raise AuthenticationError("Invalid session") from exc

    def revoke(self, token: str) -> None:
        if self.store:
            self.store.revoke(token)
