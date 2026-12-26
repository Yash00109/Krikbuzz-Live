import hashlib
import os
import secrets
from pathlib import Path

import asyncpg
from dotenv import dotenv_values
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

router = APIRouter()


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(max_length=256)


class Signup(Login):
    password: SecretStr = Field(min_length=8, max_length=256)
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


async def database():
    url = os.getenv("DATABASE_URL") or dotenv_values(
        Path(__file__).resolve().parents[2] / ".env"
    ).get("DATABASE_URL")
    if not url:
        raise HTTPException(503, "Database unavailable")
    conn = await asyncpg.connect(url, timeout=5)
    try:
        yield conn
    finally:
        await conn.close()


def derive_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3,
                          maxmem=64 * 1024**2, dklen=32)


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = derive_password(password, salt)
    return f"scrypt$32768$8$3${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    # Unknown accounts still undergo the same scrypt computation.
    salt, expected = bytes(16), bytes(32)
    if stored is not None:
        try:
            scheme, salt_hex, digest_hex = stored.rsplit("$", 2)
            if scheme != "scrypt$32768$8$3":
                return False
            salt, expected = bytes.fromhex(salt_hex), bytes.fromhex(digest_hex)
        except ValueError:
            return False
    matches = secrets.compare_digest(derive_password(password, salt), expected)
    return stored is not None and matches


async def issue_session(conn, user):
    token = secrets.token_urlsafe(32)
    await conn.execute(
        """INSERT INTO auth_sessions (token_digest, user_id, expires_at)
           VALUES ($1, $2, now() + interval '24 hours')""",
        hashlib.sha256(token.encode()).digest(), user["id"],
    )
    return {"token": token, "user": {key: user[key] for key in ("id", "email", "name", "role")}}


@router.post("/api/auth/signup", status_code=201)
async def signup(body: Signup, conn=Depends(database)):
    password_hash = await run_in_threadpool(hash_password, body.password.get_secret_value())
    async with conn.transaction():
        user = await conn.fetchrow(
            """INSERT INTO users (email, name, password_hash) VALUES ($1, $2, $3)
               ON CONFLICT (email) DO NOTHING RETURNING id, email, name, role""",
            str(body.email).lower(), body.name, password_hash,
        )
        if user is None:
            raise HTTPException(409, "Email already registered")
        return await issue_session(conn, user)


@router.post("/api/auth/login")
async def login(body: Login, conn=Depends(database)):
    user = await conn.fetchrow(
        "SELECT id, email, name, role, password_hash FROM users WHERE email=$1",
        str(body.email).lower(),
    )
    valid = await run_in_threadpool(
        verify_password, body.password.get_secret_value(), user["password_hash"] if user else None,
    )
    if not valid:
        raise HTTPException(401, "Invalid email or password")
    return await issue_session(conn, user)
