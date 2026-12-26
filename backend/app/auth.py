import hashlib
from contextlib import aclosing

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .signup import database


class UserModel(BaseModel):
    id: int
    email: str
    name: str
    role: str  # "fan" or "admin"


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
) -> UserModel | None:
    """Extract and validate a bearer token; return the user or None if absent/malformed."""
    if credentials is None:
        return None

    token = credentials.credentials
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
