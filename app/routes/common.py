from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from app.auth_utils import login_required
from app.database import SessionLocal
from app.helpers import iso
from app.models import Notification

common_bp = Blueprint("common", __name__)


@common_bp.get("/notifications")
@login_required
async def list_notifications():
    unread_only = request.args.get("unread") == "1"
    async with SessionLocal() as session:
        stmt = (
            select(Notification)
            .where(Notification.user_id == g.user.id)
            .order_by(Notification.created_at.desc())
        )
        rows = (await session.execute(stmt)).scalars().all()
        if unread_only:
            rows = [row for row in rows if not row.is_read]
        return jsonify(
            {
                "notifications": [
                    {
                        "id": row.id,
                        "title": row.title,
                        "body": row.body,
                        "kind": row.kind,
                        "is_read": row.is_read,
                        "created_at": iso(row.created_at),
                    }
                    for row in rows[:40]
                ]
            }
        )


@common_bp.post("/notifications/<int:note_id>/read")
@login_required
async def read_notification(note_id: int):
    async with SessionLocal() as session:
        row = await session.get(Notification, note_id)
        if not row or row.user_id != g.user.id:
            return jsonify({"error": "Notification not found."}), 404
        row.is_read = True
        await session.commit()
        return jsonify({"ok": True})


@common_bp.post("/notifications/read-all")
@login_required
async def read_all():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Notification).where(
                    Notification.user_id == g.user.id, Notification.is_read.is_(False)
                )
            )
        ).scalars().all()
        for row in rows:
            row.is_read = True
        await session.commit()
        return jsonify({"ok": True})
