import hashlib
import hmac
import json
import os
import secrets
import time
from uuid import uuid4

from .db import Database
import psycopg
from .errors import CommerceError
from .models import Profile


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f"{salt}:{digest}"


class Auth:
    def __init__(self, db: Database):
        self.db = db

    def _issue(self, conn, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        conn.execute("INSERT INTO tokens VALUES(?,?,?)", (hash_token(token), user_id, time.time()+int(os.getenv("TWIGGY_TOKEN_TTL_SECONDS", "86400"))))
        return token

    def create(self, profile: Profile, email: str | None = None, password: str | None = None) -> dict:
        import sqlite3
        user_id = str(uuid4())
        try:
            with self.db.connect(write=True) as conn:
                conn.execute("INSERT INTO users(id,email,password_hash,profile_json,created_at) VALUES(?,?,?,?,?)", (user_id,email.strip().lower() if email else None,password_hash(password) if password else None,profile.model_dump_json(),time.time()))
                conn.execute("INSERT INTO carts(user_id) VALUES(?)", (user_id,))
                token = self._issue(conn, user_id)
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            raise CommerceError("EMAIL_UNAVAILABLE", "This email cannot be registered", 409)
        return {"token": token}

    def login(self, email: str, password: str) -> dict:
        with self.db.connect(write=True) as conn:
            user = conn.execute("SELECT * FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
            encoded = user["password_hash"] if user else password_hash("dummy-password")
            if not user or not encoded or not hmac.compare_digest(encoded, password_hash(password, encoded.split(":")[0])):
                raise CommerceError("INVALID_CREDENTIALS", "Invalid email or password", 401)
            return {"token": self._issue(conn, user["id"])}

    def resolve(self, token: str) -> str:
        with self.db.connect() as conn:
            row = conn.execute("SELECT user_id FROM tokens WHERE token_hash=? AND expires_at>?", (hash_token(token), time.time())).fetchone()
        if not row:
            raise CommerceError("UNAUTHORIZED", "A valid, unexpired bearer token is required", 401)
        return row["user_id"]

    def logout(self, token: str):
        with self.db.connect(write=True) as conn:
            conn.execute("DELETE FROM tokens WHERE token_hash=?", (hash_token(token),))

    def profile(self, user_id: str) -> Profile:
        with self.db.connect() as conn:
            row = conn.execute("SELECT profile_json FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise CommerceError("UNAUTHORIZED", "Unknown user", 401)
        return Profile.model_validate_json(row["profile_json"])

    def update_profile(self, user_id: str, profile: Profile) -> Profile:
        with self.db.connect(write=True) as conn:
            conn.execute("UPDATE users SET profile_json=?,profile_version=profile_version+1 WHERE id=?", (profile.model_dump_json(), user_id))
        return profile
