from datetime import datetime, timedelta, timezone
from functools import wraps
from types import SimpleNamespace

import jwt
from flask import g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from app.config import Config
from app.database import SessionLocal
from app.helpers import iso
from app.models import User


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return check_password_hash(hashed, password)


def make_token(user: User) -> str:
    payload = {
        "uid": user.id,
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=Config.JWT_HOURS),
    }
    return jwt.encode(payload, Config.JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, Config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def user_to_dict(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "organization": user.organization,
        "district": user.district,
        "state": user.state,
        "parent_id": user.parent_id,
        "avatar_color": user.avatar_color,
        "created_at": iso(user.created_at),
        "initials": (user.username[:2] if user.username else "NS").upper(),
    }


def as_actor(user: User) -> SimpleNamespace:
    return SimpleNamespace(**user_to_dict(user))


def get_bearer() -> str | None:
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header.split(" ", 1)[1].strip()
    return None


async def _load_user():
    uid = None
    token = get_bearer()
    if token:
        payload = decode_token(token)
        if payload:
            uid = int(payload.get("uid") or payload.get("sub") or 0) or None
    if uid is None:
        raw = session.get("uid")
        if raw is not None:
            uid = int(raw)
    if not uid:
        return None, (jsonify({"error": "Please sign in to continue."}), 401)
    async with SessionLocal() as db:
        user = await db.get(User, uid)
        if not user:
            return None, (jsonify({"error": "Account not found."}), 401)
        g.user = as_actor(user)
        g.user_dict = user_to_dict(user)
        return user, None


def login_required(fn):
    @wraps(fn)
    async def wrapper(*args, **kwargs):
        _user, err = await _load_user()
        if err:
            return err
        return await fn(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            user, err = await _load_user()
            if err:
                return err
            if g.user.role not in roles:
                return jsonify({"error": "You do not have access to this area."}), 403
            return await fn(*args, **kwargs)

        return wrapper

    return deco
