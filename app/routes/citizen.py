import os
import uuid

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select
from werkzeug.utils import secure_filename

from app.auth_utils import roles_required
from app.config import Config
from app.database import SessionLocal
from app.gemini_ai import review_issue, transcribe_or_summarize
from app.helpers import iso, is_demo_issue, notify, notify_government, serialize_idea, serialize_issue
from app.models import Funding, Idea, Issue, ProjectUpdate, User

citizen_bp = Blueprint("citizen", __name__)


def _save_upload(file_storage, folder: str) -> str | None:
    if not file_storage or not file_storage.filename:
        return None
    ext = os.path.splitext(secure_filename(file_storage.filename))[1] or ".bin"
    name = f"{uuid.uuid4().hex}{ext}"
    dest_dir = os.path.join(Config.UPLOAD_DIR, folder)
    os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, name)
    file_storage.save(path)
    return f"/uploads/{folder}/{name}"


@citizen_bp.post("/issues")
@roles_required("citizen")
async def create_issue():
    title = (request.form.get("title") or "").strip()
    description = (request.form.get("description") or "").strip()
    audio_note = (request.form.get("audio_note") or "").strip()
    address = (request.form.get("address") or "").strip() or None
    district = (request.form.get("district") or "").strip() or None
    state = (request.form.get("state") or "").strip() or None
    try:
        latitude = float(request.form.get("latitude")) if request.form.get("latitude") else None
        longitude = float(request.form.get("longitude")) if request.form.get("longitude") else None
    except ValueError:
        return jsonify({"error": "GPS coordinates look invalid."}), 400

    description = transcribe_or_summarize(audio_note, description)
    if not title:
        title = (description or "Civic issue")[:80]
    if not description:
        return jsonify({"error": "Please describe the problem, or record audio."}), 400

    photo = request.files.get("photo")
    video = request.files.get("video")
    audio = request.files.get("audio")
    photo_bytes = photo.read() if photo and photo.filename else None
    if photo and photo.filename:
        photo.stream.seek(0)

    async with SessionLocal() as session:
        existing_rows = (await session.execute(select(Issue))).scalars().all()
        existing = [
            {
                "id": row.id,
                "title": row.title,
                "description": row.description,
                "latitude": row.latitude,
                "longitude": row.longitude,
                "status": row.status,
                "district": row.district,
            }
            for row in existing_rows
            if row.status not in ("rejected_duplicate", "rejected_quality") and not is_demo_issue(row)
        ]

    review = await review_issue(
        title=title,
        description=description,
        photo_bytes=photo_bytes,
        photo_mime=photo.mimetype if photo and photo.filename else None,
        latitude=latitude,
        longitude=longitude,
        district=district,
        existing_issues=existing,
    )

    if review["duplicate"]["duplicate"]:
        return jsonify(
            {
                "error": "Duplicate",
                "match_id": review["duplicate"].get("match_id"),
            }
        ), 409
    if review["status"] == "rejected_quality":
        return jsonify(
            {
                "error": review["gps"]["reason"] if not review["gps"]["ok"] else "Rejected",
            }
        ), 400

    arranged = review["arranged"]
    photo_path = _save_upload(photo, "photos") if photo and photo.filename else None
    video_path = _save_upload(video, "videos") if video and video.filename else None
    audio_path = _save_upload(audio, "audio") if audio and audio.filename else None

    async with SessionLocal() as session:
        issue = Issue(
            citizen_id=g.user.id,
            title=(arranged.get("title") or title)[:220],
            description=arranged.get("summary") or description,
            category=arranged.get("category") or "civic",
            photo_path=photo_path,
            video_path=video_path,
            audio_path=audio_path,
            latitude=latitude,
            longitude=longitude,
            address=address,
            district=district or None,
            state=state or None,
            status="open",
            funded_lock=False,
            ai_score=review.get("score") or 0,
            ai_summary=(arranged.get("summary") or "")[:500],
            duplicate_of_id=None,
        )
        session.add(issue)
        await session.commit()
        await session.refresh(issue)
        await notify_government(
            issue,
            "New report",
            f"{g.user.username} posted “{issue.title}”. Status: Posted.",
            "report",
        )
        payload = serialize_issue(issue, {"ai": review, "accepted": True})
        return jsonify({"issue": payload, "ai": review}), 201


@citizen_bp.get("/issues")
@roles_required("citizen")
async def my_issues():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Issue).where(Issue.citizen_id == g.user.id).order_by(Issue.created_at.desc())
            )
        ).scalars().all()
        return jsonify({"issues": [serialize_issue(row) for row in rows if not is_demo_issue(row)]})


@citizen_bp.get("/issues/<int:issue_id>/tracker")
@roles_required("citizen")
async def track_issue(issue_id: int):
    async with SessionLocal() as session:
        issue = await session.get(Issue, issue_id)
        if not issue or issue.citizen_id != g.user.id:
            return jsonify({"error": "Report not found."}), 404
        ideas = (
            await session.execute(select(Idea).where(Idea.issue_id == issue.id))
        ).scalars().all()
        funding = (
            await session.execute(select(Funding).where(Funding.issue_id == issue.id))
        ).scalar_one_or_none()
        updates = []
        if ideas:
            ids = [i.id for i in ideas]
            updates = (
                await session.execute(
                    select(ProjectUpdate)
                    .where(ProjectUpdate.idea_id.in_(ids))
                    .order_by(ProjectUpdate.created_at.asc())
                )
            ).scalars().all()
        uni_map = {}
        for idea in ideas:
            uni = await session.get(User, idea.university_id)
            uni_map[idea.id] = uni.organization or uni.username if uni else "University"
        timeline = [
            {"at": iso(issue.created_at), "label": "Submitted", "status": "open"}
        ]
        if issue.status.startswith("rejected"):
            timeline.append(
                {
                    "at": iso(issue.created_at),
                    "label": issue.status,
                    "status": issue.status,
                }
            )
        else:
            timeline.append(
                {
                    "at": iso(issue.created_at),
                    "label": "Verified",
                    "status": "verified",
                }
            )
        for idea in ideas:
            timeline.append(
                {
                    "at": iso(idea.created_at),
                    "label": uni_map[idea.id],
                    "status": idea.status,
                }
            )
        if funding:
            funder = await session.get(User, funding.funder_id)
            timeline.append(
                {
                    "at": iso(funding.created_at),
                    "label": f"₹{int(funding.amount):,}",
                    "status": "funded",
                }
            )
        for upd in updates:
            timeline.append({"at": iso(upd.created_at), "label": upd.status, "status": upd.status})
        return jsonify(
            {
                "issue": serialize_issue(issue),
                "ideas": [
                    serialize_idea(idea, {"university_name": uni_map[idea.id]}) for idea in ideas
                ],
                "timeline": timeline,
            }
        )


@citizen_bp.get("/briefing")
@roles_required("citizen")
async def briefing():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Issue).where(Issue.citizen_id == g.user.id).order_by(Issue.created_at.desc())
            )
        ).scalars().all()
        data = [serialize_issue(row) for row in rows]
        return jsonify({"count": len(data)})
