from flask import Blueprint, g, jsonify, request
from sqlalchemy import func, select

from app.auth_utils import hash_password, roles_required
from app.config import Config
from app.database import SessionLocal
from app.helpers import iso, is_demo_issue, issue_in_watch, issue_phases, serialize_idea, serialize_issue
from app.models import Funding, Idea, Issue, ProjectUpdate, User
from app.auth_utils import user_to_dict

government_bp = Blueprint("government", __name__)


def _root_user(user: User) -> User:
    return user


async def _district_for(session, user: User) -> tuple[User, str]:
    root = user
    if user.parent_id:
        parent = await session.get(User, user.parent_id)
        if parent:
            root = parent
    return root, root.district or user.district or ""


@government_bp.get("/feed")
@roles_required("government")
async def feed():
    async with SessionLocal() as session:
        root, district = await _district_for(session, g.user)
        issues = (
            await session.execute(select(Issue).order_by(Issue.created_at.desc()))
        ).scalars().all()
        payload = []
        for issue in issues:
            if is_demo_issue(issue):
                continue
            citizen = await session.get(User, issue.citizen_id)
            ideas = (await session.execute(select(Idea).where(Idea.issue_id == issue.id))).scalars().all()
            funding = (
                await session.execute(select(Funding).where(Funding.issue_id == issue.id))
            ).scalars().first()
            idea_rows = []
            universities = []
            seen_unis = set()
            timeline = [
                {
                    "at": iso(issue.created_at),
                    "label": "Posted",
                    "kind": "open",
                }
            ]
            for idea in ideas:
                uni = await session.get(User, idea.university_id)
                uni_name = uni.organization or uni.username if uni else "University"
                idea_rows.append(serialize_idea(idea, {"university_name": uni_name}))
                if idea.university_id not in seen_unis:
                    seen_unis.add(idea.university_id)
                    universities.append(uni_name)
                timeline.append(
                    {
                        "at": iso(idea.created_at),
                        "label": f"Idea · {uni_name}",
                        "kind": "idea",
                    }
                )
            funder_name = None
            amount = None
            funded_idea = None
            if funding:
                funder = await session.get(User, funding.funder_id)
                funder_name = funder.organization or funder.username if funder else None
                amount = funding.amount
                funded_idea_row = next((row for row in ideas if row.id == funding.idea_id), None)
                funded_idea = funded_idea_row.title if funded_idea_row else None
                amt_label = f"₹{int(amount):,}" if amount is not None else ""
                timeline.append(
                    {
                        "at": iso(funding.created_at),
                        "label": f"Funded · {amt_label} · {funder_name or 'Funder'}",
                        "kind": "funded",
                    }
                )
            updates = []
            if ideas:
                updates = (
                    await session.execute(
                        select(ProjectUpdate)
                        .where(ProjectUpdate.idea_id.in_([i.id for i in ideas]))
                        .order_by(ProjectUpdate.created_at.asc())
                    )
                ).scalars().all()
            for upd in updates:
                label = "Building" if upd.status == "in_progress" else "Done" if upd.status == "completed" else upd.status
                timeline.append({"at": iso(upd.created_at), "label": label, "kind": upd.status})
            payload.append(
                serialize_issue(
                    issue,
                    {
                        "citizen_name": citizen.username if citizen else None,
                        "ideas": idea_rows,
                        "idea_count": len(idea_rows),
                        "university_count": len(universities),
                        "universities": universities,
                        "funder_name": funder_name,
                        "amount": amount,
                        "funded_idea": funded_idea,
                        "in_watch": issue_in_watch(issue, district),
                        "timeline": timeline,
                        "phases": issue_phases(issue.status),
                    },
                )
            )
        return jsonify(
            {
                "district": district,
                "state": root.state,
                "read_only": True,
                "issues": payload,
            }
        )


@government_bp.get("/stats")
@roles_required("government")
async def stats():
    async with SessionLocal() as session:
        _root, district = await _district_for(session, g.user)
        issues = (await session.execute(select(Issue))).scalars().all()
        counts = {}
        real = [issue for issue in issues if not is_demo_issue(issue)]
        for issue in real:
            counts[issue.status] = counts.get(issue.status, 0) + 1
        funded_amt = 0
        if real:
            funded_amt = (
                await session.execute(
                    select(func.coalesce(func.sum(Funding.amount), 0)).where(
                        Funding.issue_id.in_([issue.id for issue in real])
                    )
                )
            ).scalar()
        return jsonify(
            {
                "district": district,
                "counts": counts,
                "total_issues": len(real),
                "funded_amount": float(funded_amt or 0),
            }
        )


@government_bp.get("/seats")
@roles_required("government")
async def seats():
    async with SessionLocal() as session:
        if g.user.parent_id:
            return jsonify({"error": "Shared logins cannot manage seats.", "read_only": True}), 403
        members = (
            await session.execute(
                select(User).where((User.id == g.user.id) | (User.parent_id == g.user.id))
            )
        ).scalars().all()
        return jsonify(
            {
                "limit": Config.GOV_SEAT_LIMIT,
                "used": len(members),
                "remaining": max(0, Config.GOV_SEAT_LIMIT - len(members)),
                "members": [user_to_dict(m) | {"is_owner": m.id == g.user.id} for m in members],
            }
        )


@government_bp.post("/seats")
@roles_required("government")
async def add_seat():
    if g.user.parent_id:
        return jsonify({"error": "Only the district owner can share this watch account."}), 403
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"error": "Shared login needs a username and password."}), 400
    async with SessionLocal() as session:
        members = (
            await session.execute(
                select(func.count(User.id)).where((User.id == g.user.id) | (User.parent_id == g.user.id))
            )
        ).scalar()
        if members >= Config.GOV_SEAT_LIMIT:
            return jsonify({"error": "This district watch account already has 5 logins."}), 409
        taken = await session.execute(select(User).where(User.username == username))
        if taken.scalar_one_or_none():
            return jsonify({"error": "That username is already taken."}), 409
        seat = User(
            username=username,
            password_hash=hash_password(password),
            email=g.user.email,
            phone=g.user.phone,
            role="government",
            organization=g.user.organization or f"{g.user.district} Watch",
            district=g.user.district,
            state=g.user.state,
            parent_id=g.user.id,
            avatar_color="#FF5A3D",
        )
        session.add(seat)
        await session.commit()
        await session.refresh(seat)
        return jsonify({"member": user_to_dict(seat)}), 201


@government_bp.delete("/seats/<int:user_id>")
@roles_required("government")
async def remove_seat(user_id: int):
    if g.user.parent_id:
        return jsonify({"error": "Shared logins cannot manage seats."}), 403
    if user_id == g.user.id:
        return jsonify({"error": "The district owner login cannot be removed."}), 400
    async with SessionLocal() as session:
        seat = await session.get(User, user_id)
        if not seat or seat.parent_id != g.user.id:
            return jsonify({"error": "Shared login not found."}), 404
        await session.delete(seat)
        await session.commit()
        return jsonify({"ok": True})
