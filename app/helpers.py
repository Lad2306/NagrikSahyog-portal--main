import re
from datetime import datetime, timezone


SEED_ISSUE_TITLES = frozenset(
    {
        "Open potholes on Ring Road near AIIMS",
        "Overflowing garbage point in Karol Bagh",
        "Broken streetlights in a village-style lane, Najafgarh",
    }
)


def is_demo_issue(issue) -> bool:
    return bool(issue) and (issue.title or "") in SEED_ISSUE_TITLES


def iso(dt):
    if not dt:
        return None
    if isinstance(dt, str):
        raw = dt.strip().replace(" ", "T")
        if not re.search(r"(Z|[+-]\d{2}:?\d{2})$", raw, re.I):
            raw += "Z"
        return raw.replace("+00:00", "Z")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


from sqlalchemy import select

from app.config import Config
from app.database import SessionLocal
from app.models import Notification, User
from app import nosql


def canonical_district(name: str | None) -> str:
    raw = re.sub(r"\s+district$", "", (name or "").strip().lower())
    alias = Config.DISTRICT_ALIASES.get(raw)
    return (alias or raw).lower()


def issue_in_watch(issue, gov_district: str | None) -> bool:
    if not gov_district:
        return True
    target = canonical_district(gov_district)
    if not target:
        return True
    if canonical_district(getattr(issue, "district", None)) == target:
        return True
    parts = filter(None, [getattr(issue, "district", None), getattr(issue, "address", None), getattr(issue, "state", None)])
    tokens = re.findall(r"[a-z]+", " ".join(parts).lower())
    if target in tokens:
        return True
    return any(canonical_district(token) == target for token in tokens)


def issue_phases(status: str | None) -> list[dict]:
    steps = [
        ("open", "Posted"),
        ("ideas_submitted", "Ideas"),
        ("funded", "Funded"),
        ("in_progress", "Building"),
        ("completed", "Done"),
    ]
    order = [key for key, _ in steps]
    cur = status or "open"
    if cur.startswith("rejected"):
        return [{"key": "open", "label": "Posted", "state": "on"}, {"key": "rejected", "label": "Rejected", "state": "now"}]
    idx = order.index(cur) if cur in order else 0
    out = []
    for i, (key, label) in enumerate(steps):
        state = "now" if i == idx else "on" if i < idx else "wait"
        out.append({"key": key, "label": label, "state": state})
    return out


async def notify_role(role: str, title: str, body: str, kind: str = "info"):
    async with SessionLocal() as session:
        rows = (await session.execute(select(User).where(User.role == role))).scalars().all()
        targets = [row.id for row in rows]
    for uid in targets:
        await notify(uid, title, body, kind)


async def notify_government(issue, title: str, body: str, kind: str = "report"):
    """Alert every government login. `issue` kept for call-site compatibility."""
    await notify_role("government", title, body, kind)


async def notify(user_id: int, title: str, body: str, kind: str = "info", payload: str | None = None):
    async with SessionLocal() as session:
        row = Notification(user_id=user_id, title=title, body=body, kind=kind, payload=payload)
        session.add(row)
        await session.commit()
    nosql.insert(
        "activity_logs",
        {
            "kind": kind,
            "user_id": user_id,
            "title": title,
            "body": body,
            "at": iso(datetime.now(timezone.utc)),
        },
    )


def serialize_issue(issue, extra: dict | None = None) -> dict:
    data = {
        "id": issue.id,
        "citizen_id": issue.citizen_id,
        "title": issue.title,
        "description": issue.description,
        "category": issue.category,
        "photo_path": issue.photo_path,
        "video_path": issue.video_path,
        "audio_path": issue.audio_path,
        "latitude": issue.latitude,
        "longitude": issue.longitude,
        "address": issue.address,
        "district": issue.district,
        "state": issue.state,
        "status": issue.status,
        "funded_lock": issue.funded_lock,
        "ai_score": issue.ai_score,
        "ai_summary": issue.ai_summary,
        "duplicate_of_id": issue.duplicate_of_id,
        "created_at": iso(issue.created_at),
        "updated_at": iso(issue.updated_at),
    }
    if extra:
        data.update(extra)
    return data


def serialize_idea(idea, extra: dict | None = None) -> dict:
    data = {
        "id": idea.id,
        "university_id": idea.university_id,
        "issue_id": idea.issue_id,
        "team_name": idea.team_name,
        "title": idea.title,
        "description": idea.description,
        "blueprint_path": idea.blueprint_path,
        "status": idea.status,
        "created_at": iso(idea.created_at),
        "updated_at": iso(idea.updated_at),
    }
    if extra:
        data.update(extra)
    return data
