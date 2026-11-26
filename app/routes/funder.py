from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from app.auth_utils import roles_required
from app.database import SessionLocal
from app.gemini_ai import compare_ideas
from app.helpers import iso, is_demo_issue, notify, notify_government, serialize_idea, serialize_issue
from app.models import Funding, Idea, Issue, User

funder_bp = Blueprint("funder", __name__)


@funder_bp.get("/problems")
@roles_required("funder")
async def problems():
    async with SessionLocal() as session:
        issues = (
            await session.execute(
                select(Issue)
                .where(Issue.status.in_(("open", "ideas_submitted", "funded", "in_progress", "completed")))
                .order_by(Issue.created_at.desc())
            )
        ).scalars().all()
        payload = []
        for issue in issues:
            if is_demo_issue(issue):
                continue
            ideas = (
                await session.execute(select(Idea).where(Idea.issue_id == issue.id).order_by(Idea.created_at.asc()))
            ).scalars().all()
            idea_rows = []
            funding = (
                await session.execute(select(Funding).where(Funding.issue_id == issue.id))
            ).scalars().first()
            locked = bool(issue.funded_lock) or bool(funding) or issue.status in (
                "funded",
                "in_progress",
                "completed",
            )
            for idea in ideas:
                uni = await session.get(User, idea.university_id)
                past = (
                    await session.execute(
                        select(Idea).where(
                            Idea.university_id == idea.university_id,
                            Idea.id != idea.id,
                        )
                    )
                ).scalars().all()
                stats = {
                    "submitted": len(past) + 1,
                    "funded": len([p for p in past if p.status in ("funded", "in_progress", "completed")])
                    + (1 if idea.status in ("funded", "in_progress", "completed") else 0),
                    "completed": len([p for p in past if p.status == "completed"])
                    + (1 if idea.status == "completed" else 0),
                    "rejected": len([p for p in past if p.status == "rejected"]),
                }
                idea_rows.append(
                    serialize_idea(
                        idea,
                        {
                            "university_name": uni.organization or uni.username if uni else "University",
                            "university_history": stats,
                            "can_fund": (not locked) and idea.status == "awaiting_funding",
                        },
                    )
                )
            funder_name = None
            amount = None
            if funding:
                funder = await session.get(User, funding.funder_id)
                funder_name = funder.organization or funder.username if funder else None
                amount = funding.amount
            payload.append(
                serialize_issue(
                    issue,
                    {
                        "ideas": idea_rows,
                        "funded_lock": locked,
                        "can_fund_any": any(row["can_fund"] for row in idea_rows),
                        "funder_name": funder_name,
                        "amount": amount,
                    },
                )
            )
        return jsonify({"problems": payload})


@funder_bp.get("/compare/<int:issue_id>")
@roles_required("funder")
async def compare(issue_id: int):
    async with SessionLocal() as session:
        issue = await session.get(Issue, issue_id)
        if not issue:
            return jsonify({"error": "Problem not found."}), 404
        ideas = (await session.execute(select(Idea).where(Idea.issue_id == issue.id))).scalars().all()
        idea_payload = []
        history = []
        for idea in ideas:
            uni = await session.get(User, idea.university_id)
            idea_payload.append(
                serialize_idea(idea, {"university_name": uni.organization or uni.username if uni else "University"})
            )
            past = (
                await session.execute(select(Idea).where(Idea.university_id == idea.university_id))
            ).scalars().all()
            history.append(
                {
                    "university": uni.organization or uni.username if uni else "University",
                    "ideas": [{"title": p.title, "status": p.status} for p in past],
                }
            )
        result = compare_ideas(serialize_issue(issue), idea_payload, history)
        return jsonify({"comparison": result})


@funder_bp.post("/fund")
@roles_required("funder")
async def fund_idea():
    data = request.get_json(silent=True) or {}
    idea_id = data.get("idea_id")
    try:
        amount = float(data.get("amount") or 0)
    except (TypeError, ValueError):
        return jsonify({"error": "Enter a valid funding amount."}), 400
    if not idea_id or amount <= 0:
        return jsonify({"error": "Choose an idea and enter the funding amount."}), 400

    async with SessionLocal() as session:
        idea = await session.get(Idea, int(idea_id))
        if not idea:
            return jsonify({"error": "Idea not found."}), 404
        issue = await session.get(Issue, idea.issue_id)
        if not issue:
            return jsonify({"error": "Linked problem not found."}), 404
        existing = (
            await session.execute(select(Funding).where(Funding.issue_id == issue.id))
        ).scalars().first()
        if issue.funded_lock or existing or issue.status in ("funded", "in_progress", "completed"):
            return jsonify({"error": "This problem is already funded. Another funder cannot fund it."}), 409
        if idea.status != "awaiting_funding":
            return jsonify({"error": "This idea is not waiting for funding."}), 400

        issue.funded_lock = True
        issue.status = "funded"
        idea.status = "funded"
        others = (
            await session.execute(
                select(Idea).where(Idea.issue_id == issue.id, Idea.id != idea.id)
            )
        ).scalars().all()
        for other in others:
            other.status = "rejected"

        funding = Funding(
            funder_id=g.user.id,
            idea_id=idea.id,
            issue_id=issue.id,
            amount=amount,
        )
        session.add(funding)
        await session.commit()

        funder_name = g.user.organization or g.user.username
        await notify(
            idea.university_id,
            "Your idea is funded",
            f"{funder_name} funded “{idea.title}” with ₹{int(amount):,}.",
            "funded",
        )
        for other in others:
            await notify(
                other.university_id,
                "Idea not selected",
                f"Another university was funded for “{issue.title}”. Your idea is marked rejected.",
                "rejected",
            )
        await notify(
            issue.citizen_id,
            "A funder backed a solution",
            f"{funder_name} funded a university idea for your report.",
            "funded",
        )
        await notify_government(
            issue,
            "Funded",
            f"{funder_name} funded “{idea.title}” on “{issue.title}” with ₹{int(amount):,}. Status: Funded.",
            "funded",
        )
        other_funders = (
            await session.execute(select(User).where(User.role == "funder", User.id != g.user.id))
        ).scalars().all()
        for other_funder in other_funders:
            await notify(
                other_funder.id,
                "Problem funded",
                f"“{issue.title}” is already funded. You can still fund ideas on other problems.",
                "funded",
            )
        return jsonify({"ok": True, "locked": True})


@funder_bp.get("/history")
@roles_required("funder")
async def history():
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Funding).where(Funding.funder_id == g.user.id).order_by(Funding.created_at.desc())
            )
        ).scalars().all()
        payload = []
        for row in rows:
            issue = await session.get(Issue, row.issue_id)
            if is_demo_issue(issue):
                continue
            idea = await session.get(Idea, row.idea_id)
            uni = await session.get(User, idea.university_id) if idea else None
            payload.append(
                {
                    "id": row.id,
                    "amount": row.amount,
                    "created_at": iso(row.created_at),
                    "idea": serialize_idea(idea) if idea else None,
                    "issue": serialize_issue(issue) if issue else None,
                    "university_name": uni.organization or uni.username if uni else None,
                    "project_status": idea.status if idea else None,
                }
            )
        return jsonify({"history": payload})
