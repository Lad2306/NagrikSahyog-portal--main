"""Document store: MongoDB when MONGO_URI is set, otherwise JSON files on disk."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_mongo_client = None
_mongo_db = None
_nosql_dir = None


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def init_nosql(nosql_dir: str, mongo_uri: str = ""):
    global _mongo_client, _mongo_db, _nosql_dir
    _nosql_dir = Path(nosql_dir)
    _nosql_dir.mkdir(parents=True, exist_ok=True)

    if mongo_uri:
        try:
            from pymongo import MongoClient

            _mongo_client = MongoClient(mongo_uri, serverSelectionTimeoutMS=2500)
            _mongo_client.admin.command("ping")
            _mongo_db = _mongo_client.get_default_database()
            if _mongo_db.name == "test" or not mongo_uri.rsplit("/", 1)[-1]:
                _mongo_db = _mongo_client["nagriksahyog"]
        except Exception:
            _mongo_client = None
            _mongo_db = None


def _file(collection: str) -> Path:
    return _nosql_dir / f"{collection}.json"


def _read(collection: str) -> list[dict]:
    path = _file(collection)
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as fh:
        try:
            return json.load(fh)
        except json.JSONDecodeError:
            return []


def _write(collection: str, rows: list[dict]):
    path = _file(collection)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2, default=str)


def insert(collection: str, doc: dict[str, Any]) -> str:
    payload = dict(doc)
    payload.setdefault("_id", str(uuid.uuid4()))
    payload.setdefault("created_at", _now())
    if _mongo_db is not None:
        _mongo_db[collection].insert_one(payload)
        return str(payload["_id"])
    with _lock:
        rows = _read(collection)
        rows.append(payload)
        _write(collection, rows)
    return str(payload["_id"])


def find(collection: str, query: dict[str, Any] | None = None, limit: int = 200) -> list[dict]:
    query = query or {}
    if _mongo_db is not None:
        cursor = _mongo_db[collection].find(query).sort("created_at", -1).limit(limit)
        rows = []
        for item in cursor:
            item["_id"] = str(item.get("_id"))
            rows.append(item)
        return rows
    with _lock:
        rows = _read(collection)
    matched = []
    for row in reversed(rows):
        if all(row.get(k) == v for k, v in query.items()):
            matched.append(row)
            if len(matched) >= limit:
                break
    return matched


def backend_name() -> str:
    return "mongodb" if _mongo_db is not None else "json-document-store"
