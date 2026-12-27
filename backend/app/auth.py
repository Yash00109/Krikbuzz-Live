import hashlib
import re
from contextlib import aclosing

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .signup import database


class UserModel(BaseModel):
    id: int
    email: str
    name: str
    role: str  # "fan" or "admin"


async def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
) -> UserModel | None:
    """Allow anonymous access only when the Authorization header is absent."""
    headers = request.headers.getlist("authorization")
    if not headers:
        return None
    token = credentials.credentials.lstrip(" ") if credentials else ""
    # The issuer uses token_urlsafe(32), yielding 43 unpadded base64url characters.
    if len(headers) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    token_digest = hashlib.sha256(token.encode()).digest()

    async with aclosing(database()) as connections:
        conn = await anext(connections)
        row = await conn.fetchrow(
            "SELECT id, email, name, role FROM users WHERE id="
            "(SELECT user_id FROM auth_sessions WHERE token_digest=$1 AND expires_at > now())",
            token_digest,
        )
        if row is None:
            raise HTTPException(401, "Unknown or expired token", headers={"WWW-Authenticate": "Bearer"})
        return UserModel(**dict(row))


async def get_current_user(
    user: UserModel | None = Depends(get_optional_user),
) -> UserModel:
    """Return the authenticated user, or raise 401 if not authenticated."""
    if user is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    return user


async def get_current_fan(
    user: UserModel = Depends(get_current_user),
) -> UserModel:
    """Require the fan role after authentication."""
    if user.role != "fan":
        raise HTTPException(403, "Fan-only operation required")
    return user


async def get_current_admin(
    user: UserModel = Depends(get_current_user),
) -> UserModel:
    """Require the admin role after authentication."""
    if user.role != "admin":
        raise HTTPException(403, "Admin access required")
    return user
