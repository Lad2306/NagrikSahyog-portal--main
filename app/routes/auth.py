from flask import Blueprint, g as flask_g, jsonify, request, session
from sqlalchemy import func, select
import socket

from app.auth_utils import (
    hash_password,
    login_required,
    make_token,
    user_to_dict,
    verify_password,
)
from app.config import Config
from app.database import SessionLocal
from app.models import User

auth_bp = Blueprint("auth", __name__)

AVATARS = ["#FF5A3D", "#1F2A37", "#E07A2F", "#2F9E6E", "#5B6775"]


def lan_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


@auth_bp.get("/meta")
async def meta():
    host = (request.host or "127.0.0.1:8000").split(":")[0]
    port = "8000"
    if ":" in (request.host or ""):
        port = request.host.rsplit(":", 1)[-1]
    ip = lan_ip()
    return jsonify(
        {
            "roles": [
                {"id": "citizen", "label": "Normal Citizen"},
                {"id": "university", "label": "University"},
                {"id": "funder", "label": "Funder / CSR"},
                {"id": "government", "label": "Government"},
            ],
            "districts": [{"district": d, "state": s} for d, s in Config.DISTRICTS],
            "district_aliases": getattr(Config, "DISTRICT_ALIASES", {}),
            "maps_key": Config.GOOGLE_MAPS_API_KEY,
            "lan_url": f"http://{ip}:{port}",
            "host": host,
        }
    )


@auth_bp.post("/register")
async def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    email = (data.get("email") or "").strip() or None
    phone = (data.get("phone") or "").strip() or None
    role = (data.get("role") or "").strip()
    organization = (data.get("organization") or "").strip() or None
    district = (data.get("district") or "").strip() or None

    if not username or not password:
        return jsonify({"error": "Username and password are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400
    if role not in Config.ROLES:
        return jsonify({"error": "Please choose a valid role."}), 400
    if not email and not phone:
        return jsonify({"error": "Please add an email or a phone number."}), 400

    district_state = {d: s for d, s in Config.DISTRICTS}
    state = district_state.get(district) if district else None

    async with SessionLocal() as db:
        exists = await db.execute(select(User).where(User.username == username))
        if exists.scalar_one_or_none():
            return jsonify({"error": "That username is already taken."}), 409

        if role == "government":
            if not district:
                return jsonify({"error": "Government accounts must choose a district."}), 400
            taken = await db.execute(
                select(User).where(
                    User.role == "government",
                    User.district == district,
                    User.parent_id.is_(None),
                )
            )
            if taken.scalar_one_or_none():
                return jsonify(
                    {"error": f"A government watch account already exists for {district}."}
                ), 409

        if role == "university" and not organization:
            organization = username
        if role == "funder" and not organization:
            organization = username

        count = (await db.execute(select(func.count(User.id)))).scalar() or 0
        user = User(
            username=username,
            password_hash=hash_password(password),
            email=email,
            phone=phone,
            role=role,
            organization=organization,
            district=district,
            state=state,
            avatar_color=AVATARS[count % len(AVATARS)],
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        token = make_token(user)
        payload = user_to_dict(user)
        session["uid"] = user.id
        session["role"] = user.role
        return jsonify({"token": token, "user": payload}), 201


@auth_bp.post("/login")
async def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    async with SessionLocal() as db:
        result = await db.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()
        if not user or not verify_password(password, user.password_hash):
            return jsonify({"error": "Username or password is incorrect."}), 401
        session["uid"] = user.id
        session["role"] = user.role
        return jsonify({"token": make_token(user), "user": user_to_dict(user)})


@auth_bp.post("/logout")
async def logout():
    session.clear()
    return jsonify({"ok": True})


@auth_bp.get("/me")
@login_required
async def me():
    return jsonify({"user": flask_g.user_dict})


@auth_bp.get("/profile")
@login_required
async def profile():
    return jsonify({"user": flask_g.user_dict})
