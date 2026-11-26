"""Gemini AI layer with a local heuristic fallback so the app still runs without a key."""

from __future__ import annotations

import json
import math
import os
import re
from typing import Any

from app.config import Config
from app import nosql

INDIA_BOX = (6.5, 37.2, 68.0, 97.5)


def _haversine(lat1, lon1, lat2, lon2) -> float:
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _in_india(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return False
    return INDIA_BOX[0] <= lat <= INDIA_BOX[1] and INDIA_BOX[2] <= lng <= INDIA_BOX[3]


def _model():
    key = Config.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
    if not key:
        return None
    try:
        import google.generativeai as genai

        genai.configure(api_key=key)
        for name in ("gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-flash-latest"):
            try:
                return genai.GenerativeModel(name)
            except Exception:
                continue
        return genai.GenerativeModel("gemini-1.5-flash")
    except Exception:
        return None


def _safe_json(text: str) -> dict:
    if not text:
        return {}
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return {}
    return {}


def _heuristic_photo(photo_bytes: bytes | None) -> dict:
    if not photo_bytes:
        return {"ok": False, "reason": "No photo was attached.", "score": 0.2}
    size = len(photo_bytes)
    if size < 8_000:
        return {"ok": False, "reason": "Photo looks too small or unclear.", "score": 0.3}
    return {"ok": True, "reason": "Photo size looks acceptable.", "score": 0.78}


CATEGORIES = (
    "roads",
    "water",
    "waste",
    "electricity",
    "education",
    "health",
    "environment",
    "safety",
    "civic",
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _heuristic_duplicate(title: str, description: str, lat, lng, existing: list[dict]) -> dict:
    title_l = _norm(title)
    desc_l = _norm(description)
    words = set(re.findall(r"[a-zA-Z]{3,}", desc_l))
    for item in existing:
        if item.get("status") in ("rejected_duplicate", "rejected_quality"):
            continue
        dist = None
        if lat is not None and lng is not None and item.get("latitude") and item.get("longitude"):
            dist = _haversine(lat, lng, item["latitude"], item["longitude"])
        other_title = _norm(item.get("title") or "")
        title_same = bool(title_l and other_title and (title_l == other_title or title_l in other_title or other_title in title_l))
        other = set(re.findall(r"[a-zA-Z]{3,}", _norm(item.get("description") or "")))
        overlap = len(words & other) / max(1, len(words)) if words and other else 0
        near = dist is not None and dist < 150
        close = dist is not None and dist < 400
        if (near and (title_same or overlap > 0.3)) or (title_same and close):
            return {
                "duplicate": True,
                "match_id": item.get("id"),
                "reason": f"#{item.get('id')}",
            }
    return {"duplicate": False, "match_id": None, "reason": "unique"}


def _heuristic_arrange(title, description) -> dict:
    text = f"{title} {description}".lower()
    mapping = [
        ("road", "roads"),
        ("pothole", "roads"),
        ("traffic", "roads"),
        ("water", "water"),
        ("drain", "water"),
        ("garbage", "waste"),
        ("waste", "waste"),
        ("light", "electricity"),
        ("electric", "electricity"),
        ("school", "education"),
        ("hospital", "health"),
        ("park", "environment"),
        ("tree", "environment"),
        ("safety", "safety"),
        ("crime", "safety"),
    ]
    category = "civic"
    for needle, cat in mapping:
        if needle in text:
            category = cat
            break
    severity = "medium"
    if any(w in text for w in ("urgent", "danger", "accident", "flood", "collapse")):
        severity = "high"
    clean_title = (title or description or "Civic issue").strip()
    clean_title = re.sub(r"\s+", " ", clean_title)[:80]
    if clean_title:
        clean_title = clean_title[0].upper() + clean_title[1:]
    summary = re.sub(r"\s+", " ", (description or title or "").strip())[:800]
    return {
        "title": clean_title,
        "category": category if category in CATEGORIES else "civic",
        "severity": severity,
        "summary": summary,
    }


async def review_issue(
    *,
    title: str,
    description: str,
    photo_bytes: bytes | None,
    photo_mime: str | None,
    latitude: float | None,
    longitude: float | None,
    district: str | None,
    existing_issues: list[dict],
) -> dict:
    gps_ok = latitude is not None and longitude is not None
    gps = {
        "ok": gps_ok,
        "reason": "GPS" if gps_ok else "GPS",
        "latitude": latitude,
        "longitude": longitude,
    }
    photo = _heuristic_photo(photo_bytes)
    duplicate = _heuristic_duplicate(title, description, latitude, longitude, existing_issues)
    arranged = _heuristic_arrange(title, description)

    model = _model()
    used_gemini = False
    if model:
        try:
            prompt = (
                "You arrange citizen civic reports for a database. "
                "1) Detect duplicates against existing issues (same problem near the same GPS). "
                "2) Produce a clean title (max 80 chars), category, severity, and a 2-4 sentence summary. "
                f"Category must be one of: {', '.join(CATEGORIES)}. "
                "Do not invent facts. Return JSON only: photo_ok, photo_reason, gps_ok, gps_reason, "
                "duplicate, duplicate_reason, match_id, title, category, severity, summary, accept. "
                f"Title: {title}\nDescription: {description}\n"
                f"GPS: {latitude},{longitude} District:{district}\n"
                f"Existing issues: {json.dumps(existing_issues[:12], default=str)[:4000]}"
            )
            parts: list[Any] = [prompt]
            if photo_bytes:
                parts.append({"mime_type": photo_mime or "image/jpeg", "data": photo_bytes})
            response = model.generate_content(parts)
            parsed = _safe_json(getattr(response, "text", "") or "")
            if parsed:
                used_gemini = True
                photo = {
                    "ok": bool(parsed.get("photo_ok", photo["ok"])),
                    "reason": parsed.get("photo_reason") or photo["reason"],
                    "score": 0.9 if parsed.get("photo_ok") else 0.35,
                }
                gps = {
                    "ok": bool(parsed.get("gps_ok", gps["ok"])),
                    "reason": parsed.get("gps_reason") or gps["reason"],
                    "latitude": latitude,
                    "longitude": longitude,
                }
                duplicate = {
                    "duplicate": bool(parsed.get("duplicate", False)),
                    "match_id": parsed.get("match_id"),
                    "reason": parsed.get("duplicate_reason") or duplicate["reason"],
                }
                arranged = {
                    "title": (parsed.get("title") or arranged["title"])[:80],
                    "category": parsed.get("category")
                    if parsed.get("category") in CATEGORIES
                    else arranged["category"],
                    "severity": parsed.get("severity") or arranged["severity"],
                    "summary": parsed.get("summary") or arranged["summary"],
                }
        except Exception as exc:
            nosql.insert("ai_reviews", {"kind": "gemini_error", "error": str(exc)})

    accept = photo["ok"] and gps["ok"] and not duplicate["duplicate"]
    if not photo_bytes:
        # Allow text+GPS reports without photo, but mark lower confidence
        accept = gps["ok"] and not duplicate["duplicate"]
        photo["ok"] = True
        photo["reason"] = photo.get("reason") + " Report accepted without photo for accessibility."

    status = "open"
    if duplicate["duplicate"]:
        status = "rejected_duplicate"
        accept = False
    elif not gps["ok"]:
        status = "rejected_quality"
        accept = False

    result = {
        "accept": accept,
        "status": status,
        "photo": photo,
        "gps": gps,
        "duplicate": duplicate,
        "arranged": arranged,
        "engine": "gemini" if used_gemini else "heuristic",
        "score": round((photo.get("score", 0.5) + (1 if gps["ok"] else 0.2)) / 2, 2),
    }
    nosql.insert("ai_reviews", {"kind": "issue_review", **result, "title": title})
    return result


def transcribe_or_summarize(audio_note: str | None, description: str) -> str:
    text = (description or "").strip()
    if audio_note:
        text = f"{text}\n{audio_note}".strip()
    model = _model()
    if not model or not text:
        return text
    try:
        response = model.generate_content(
            "Rewrite this citizen civic complaint in clear English in 4-6 sentences. "
            "Keep facts, place, and urgency. Do not invent details.\n\n" + text
        )
        cleaned = (getattr(response, "text", "") or "").strip()
        return cleaned or text
    except Exception:
        return text


def compare_ideas(issue: dict, ideas: list[dict], previous: list[dict]) -> dict:
    fallback = {
        "winner_hint": ideas[0]["id"] if ideas else None,
        "summary": "Compare blueprint completeness, student-team clarity, and past delivery of each university.",
        "points": [
            {
                "idea_id": item["id"],
                "title": item.get("title"),
                "university": item.get("title"),
                "score": 70,
                "note": "",
            }
            for item in ideas
        ],
    }
    model = _model()
    if not model or not ideas:
        nosql.insert("idea_comparisons", {"issue_id": issue.get("id"), **fallback, "engine": "heuristic"})
        return fallback
    try:
        prompt = (
            "You help CSR funders compare university hackathon ideas for one civic problem. "
            "Score each idea 0-100 on novelty, feasibility, cost sense, and the university's past record. "
            "Return JSON: summary, points:[{idea_id, university, score, note}], winner_hint. "
            f"Problem: {json.dumps(issue, default=str)[:2500]}\n"
            f"Ideas: {json.dumps(ideas, default=str)[:5000]}\n"
            f"University history: {json.dumps(previous, default=str)[:3000]}"
        )
        parsed = _safe_json(getattr(model.generate_content(prompt), "text", "") or "")
        if parsed:
            nosql.insert("idea_comparisons", {"issue_id": issue.get("id"), **parsed, "engine": "gemini"})
            return parsed
    except Exception as exc:
        nosql.insert("idea_comparisons", {"kind": "gemini_error", "error": str(exc)})
    nosql.insert("idea_comparisons", {"issue_id": issue.get("id"), **fallback, "engine": "heuristic"})
    return fallback


def tracking_help(role: str, records: list[dict]) -> str:
    if not records:
        return "Nothing to track yet. New activity will appear here."
    model = _model()
    if not model:
        latest = records[0]
        return f"Latest update: {latest.get('title') or latest.get('status') or 'in progress'}."
    try:
        response = model.generate_content(
            f"Write a short 2-sentence status briefing for a {role} on NagrikSahyog.\n"
            f"Records: {json.dumps(records[:8], default=str)[:3500]}"
        )
        return (getattr(response, "text", "") or "").strip()
    except Exception:
        return "Your tracker is up to date. Open any card for the full timeline."
