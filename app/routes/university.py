import os
import uuid

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select
from werkzeug.utils import secure_filename

from app.auth_utils import roles_required
from app.config import Config
from app.database import SessionLocal
from app.helpers import is_demo_issue, notify, notify_government, notify_role, serialize_idea, serialize_issue
from app.models import Funding, Idea, Issue, ProjectUpdate, User

university_bp = Blueprint("university", __name__)


@university_bp.get("/issues")
@roles_required("university")
async def open_issues():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Issue)
                .where(Issue.status.in_(("open", "ideas_submitted")))
                .where(Issue.funded_lock.is_(False))
                .order_by(Issue.created_at.desc())
            )
        ).scalars().all()
        mine = (
            await session.execute(select(Idea.issue_id).where(Idea.university_id == g.user.id))
        ).scalars().all()
        submitted = set(mine)
        payload = []
        for row in rows:
            if is_demo_issue(row):
                continue
            citizen = await session.get(User, row.citizen_id)
            payload.append(
                serialize_issue(
                    row,
                    {
                        "citizen_name": citizen.username if citizen else "Citizen",
                        "already_submitted": row.id in submitted,
                    },
                )
            )
        return jsonify({"issues": payload})


@university_bp.post("/ideas")
@roles_required("university")
async def submit_idea():
    issue_id = request.form.get("issue_id")
    title = (request.form.get("title") or "").strip()
    description = (request.form.get("description") or "").strip()
    team_name = (request.form.get("team_name") or "").strip() or "Student Team"
    if not issue_id or not title or not description:
        return jsonify({"error": "Idea title, blueprint note and problem are required."}), 400

    async with SessionLocal() as session:
        issue = await session.get(Issue, int(issue_id))
        if not issue or issue.funded_lock or issue.status not in ("open", "ideas_submitted"):
            return jsonify({"error": "This problem is locked or not open for ideas."}), 400
        existing = (
            await session.execute(
                select(Idea).where(Idea.university_id == g.user.id, Idea.issue_id == issue.id)
            )
        ).scalar_one_or_none()
        if existing:
            return jsonify({"error": "Your university already submitted an idea on this problem."}), 409

        blueprint = request.files.get("blueprint")
        blueprint_path = None
        if blueprint and blueprint.filename:
            ext = os.path.splitext(secure_filename(blueprint.filename))[1] or ".pdf"
            name = f"{uuid.uuid4().hex}{ext}"
            dest = os.path.join(Config.UPLOAD_DIR, "blueprints")
            os.makedirs(dest, exist_ok=True)
            blueprint.save(os.path.join(dest, name))
            blueprint_path = f"/uploads/blueprints/{name}"

        idea = Idea(
            university_id=g.user.id,
            issue_id=issue.id,
            team_name=team_name,
            title=title,
            description=description,
            blueprint_path=blueprint_path,
            status="awaiting_funding",
        )
        issue.status = "ideas_submitted"
        session.add(idea)
        await session.commit()
        await session.refresh(idea)
        idea_count = (
            await session.execute(select(Idea).where(Idea.issue_id == issue.id))
        ).scalars().all()
        n = len(idea_count)
        uni_label = g.user.organization or g.user.username
        await notify(
            issue.citizen_id,
            "A university picked up your report",
            f"{uni_label} submitted a solution idea.",
            "idea",
        )
        await notify_government(
            issue,
            "Idea submitted",
            f"{uni_label} submitted an idea for “{issue.title}”. Universities with ideas: {n}. Status: Ideas.",
            "idea",
        )
        await notify_role(
            "funder",
            "New idea",
            f"{uni_label} posted an idea on “{issue.title}”.",
            "idea",
        )
        return jsonify({"idea": serialize_idea(idea)}), 201


@university_bp.get("/ideas")
@roles_required("university")
async def idea_history():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Idea).where(Idea.university_id == g.user.id).order_by(Idea.created_at.desc())
            )
        ).scalars().all()
        payload = []
        for idea in rows:
            issue = await session.get(Issue, idea.issue_id)
            if is_demo_issue(issue):
                continue
            funding = (
                await session.execute(select(Funding).where(Funding.idea_id == idea.id))
            ).scalar_one_or_none()
            funder_name = None
            amount = None
            if funding:
                funder = await session.get(User, funding.funder_id)
                funder_name = funder.organization or funder.username if funder else None
                amount = funding.amount
            payload.append(
                serialize_idea(
                    idea,
                    {
                        "issue": serialize_issue(issue) if issue else None,
                        "funder_name": funder_name,
                        "amount": amount,
                    },
                )
            )
        return jsonify({"ideas": payload})


@university_bp.get("/status")
@roles_required("university")
async def status_board():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Idea).where(Idea.university_id == g.user.id).order_by(Idea.created_at.desc())
            )
        ).scalars().all()
        awaiting, funded, building, done, rejected = [], [], [], [], []
        for idea in rows:
            issue = await session.get(Issue, idea.issue_id)
            if is_demo_issue(issue):
                continue
            funding = (
                await session.execute(select(Funding).where(Funding.idea_id == idea.id))
            ).scalar_one_or_none()
            item = serialize_idea(
                idea,
                {
                    "issue": serialize_issue(issue) if issue else None,
                    "amount": funding.amount if funding else None,
                    "funder_id": funding.funder_id if funding else None,
                },
            )
            if idea.status == "awaiting_funding":
                awaiting.append(item)
            elif idea.status == "funded":
                funded.append(item)
            elif idea.status == "in_progress":
                building.append(item)
            elif idea.status == "completed":
                done.append(item)
            elif idea.status == "rejected":
                rejected.append(item)
        return jsonify(
            {
                "awaiting": awaiting,
                "funded": funded,
                "in_progress": building,
                "completed": done,
                "rejected": rejected,
            }
        )


@university_bp.post("/ideas/<int:idea_id>/progress")
@roles_required("university")
async def mark_progress(idea_id: int):
    async with SessionLocal() as session:
        idea = await session.get(Idea, idea_id)
        if not idea or idea.university_id != g.user.id:
            return jsonify({"error": "Idea not found."}), 404
        if idea.status not in ("funded", "in_progress"):
            return jsonify({"error": "Only funded ideas can move to construction."}), 400
        idea.status = "in_progress"
        issue = await session.get(Issue, idea.issue_id)
        if issue:
            issue.status = "in_progress"
        session.add(
            ProjectUpdate(
                idea_id=idea.id,
                university_id=g.user.id,
                status="in_progress",
                note="in_progress",
            )
        )
        await session.commit()
        funding = (
            await session.execute(select(Funding).where(Funding.idea_id == idea.id))
        ).scalar_one_or_none()
        if funding:
            await notify(
                funding.funder_id,
                "Work has started",
                f"{g.user.organization or g.user.username} started building “{idea.title}”.",
                "progress",
            )
        if issue:
            await notify_government(
                issue,
                "Building started",
                f"{g.user.organization or g.user.username} started work on “{issue.title}”. Status: Building.",
                "progress",
            )
        return jsonify({"ok": True})


@university_bp.post("/ideas/<int:idea_id>/complete")
@roles_required("university")
async def mark_complete(idea_id: int):
    async with SessionLocal() as session:
        idea = await session.get(Idea, idea_id)
        if not idea or idea.university_id != g.user.id:
            return jsonify({"error": "Idea not found."}), 404
        if idea.status not in ("funded", "in_progress"):
            return jsonify({"error": "This idea is not in a completable state."}), 400
        idea.status = "completed"
        issue = await session.get(Issue, idea.issue_id)
        if issue:
            issue.status = "completed"
        session.add(
            ProjectUpdate(
                idea_id=idea.id,
                university_id=g.user.id,
                status="completed",
                note="completed",
            )
        )
        await session.commit()
        funding = (
            await session.execute(select(Funding).where(Funding.idea_id == idea.id))
        ).scalar_one_or_none()
        if funding:
            await notify(
                funding.funder_id,
                "Project completed",
                f"{g.user.organization or g.user.username} finished “{idea.title}” and tested it successfully.",
                "completed",
            )
        if issue:
            await notify(
                issue.citizen_id,
                "Your civic problem has a finished solution",
                f"The funded project “{idea.title}” is complete.",
                "completed",
            )
            await notify_government(
                issue,
                "Project done",
                f"“{issue.title}” is complete. Status: Done.",
                "completed",
            )
        return jsonify({"ok": True})
