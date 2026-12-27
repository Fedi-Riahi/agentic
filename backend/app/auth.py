import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import User, get_session

bearer = HTTPBearer(auto_error=False)


def secret() -> str:
    value = os.getenv("AUTH_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("Set AUTH_SECRET (32+ characters) in .env")
    return value


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def create_token(user_id: str) -> str:
    expires = datetime.now(UTC) + timedelta(hours=8)
    return jwt.encode({"sub": user_id, "exp": expires}, secret(), algorithm="HS256")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> User:
    error = HTTPException(401, "Sign in again")
    if credentials is None:
        raise error
    try:
        claims = jwt.decode(credentials.credentials, secret(), algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise error from None
    user = session.get(User, claims.get("sub"))
    if user is None:
        raise error
    return user
