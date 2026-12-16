import binascii
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from dotenv import load_dotenv

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.database import get_user_by_id
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

security = HTTPBearer(auto_error=False)

TOKEN_LIFETIME_SECONDS = 8 * 60 * 60
PASSWORD_HASH_LENGTH = 64


def _get_secret():
    secret = os.getenv("DEBUGNEX_AUTH_SECRET")

    if not secret or len(secret) < 32:
        raise RuntimeError(
            "DEBUGNEX_AUTH_SECRET must be configured "
            "with at least 32 characters."
        )

    return secret.encode("utf-8")


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")

    salt = secrets.token_bytes(16)

    password_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=PASSWORD_HASH_LENGTH,
    )

    return (
        base64.urlsafe_b64encode(salt).decode("ascii")
        + "$"
        + base64.urlsafe_b64encode(password_hash).decode("ascii")
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_text, hash_text = stored_hash.split("$", 1)

        salt = base64.urlsafe_b64decode(salt_text)
        expected_hash = base64.urlsafe_b64decode(hash_text)

        actual_hash = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=PASSWORD_HASH_LENGTH,
        )

        return hmac.compare_digest(actual_hash, expected_hash)

    except (ValueError, TypeError):
        return False


def _encode_segment(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode_segment(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def create_access_token(user_id: int, email: str) -> str:
    now = int(time.time())

    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + TOKEN_LIFETIME_SECONDS,
    }

    encoded_payload = _encode_segment(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    )

    signature = hmac.new(
        _get_secret(),
        encoded_payload.encode("ascii"),
        hashlib.sha256,
    ).digest()

    return encoded_payload + "." + _encode_segment(signature)


def decode_access_token(token: str) -> dict:
    try:
        encoded_payload, encoded_signature = token.split(".", 1)

        expected_signature = hmac.new(
            _get_secret(),
            encoded_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()

        supplied_signature = _decode_segment(encoded_signature)

        if not hmac.compare_digest(
            expected_signature, supplied_signature
        ):
            raise ValueError("Invalid token signature.")

        payload = json.loads(_decode_segment(encoded_payload))

        if not isinstance(payload.get("sub"), int):
            raise ValueError("Invalid user identifier.")

        if payload.get("exp", 0) <= int(time.time()):
            raise ValueError("Token expired.")

        return payload

    except (ValueError, TypeError, KeyError, json.JSONDecodeError, binascii.Error):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user = get_user_by_id(payload["sub"])

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User account not found.",
        )

    return user


def hash_password_reset_otp(email: str, otp: str) -> str:
    """Hash a one-time code while binding it to the account email."""
    return hmac.new(
        _get_secret(),
        f"password-reset:{email.lower().strip()}:{otp}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
