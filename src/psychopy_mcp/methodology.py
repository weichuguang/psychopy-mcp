"""Load the versioned protocol knowledge base (claims and method profiles)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent / "data"


class KnowledgeError(RuntimeError):
    pass


def load_catalog() -> dict[str, Any]:
    claims = json.loads((DATA_DIR / "claims.json").read_text(encoding="utf-8"))
    methods = json.loads((DATA_DIR / "methods.json").read_text(encoding="utf-8"))
    claim_ids = [c["id"] for c in claims.get("claims", [])]
    if len(claim_ids) != len(set(claim_ids)):
        raise KnowledgeError("Duplicate claim IDs in claims.json")
    profile_ids = [p["id"] for p in methods.get("profiles", [])]
    if len(profile_ids) != len(set(profile_ids)):
        raise KnowledgeError("Duplicate profile IDs in methods.json")
    known = set(claim_ids)
    for profile in methods.get("profiles", []):
        missing = [c for c in profile.get("claims", []) if c not in known]
        if missing:
            raise KnowledgeError(f"Method {profile['id']} cites unknown claims: {missing}")
    return {
        "version": claims.get("version"),
        "baseline": claims.get("baseline"),
        "claims": {c["id"]: c for c in claims.get("claims", [])},
        "profiles": {p["id"]: p for p in methods.get("profiles", [])},
        "topics": sorted({c["topic"] for c in claims.get("claims", [])}),
        "stages": sorted({p["stage"] for p in methods.get("profiles", [])}),
    }


def summary() -> dict:
    cat = load_catalog()
    by_action: dict[str, int] = {}
    for p in cat["profiles"].values():
        by_action[p["action"]] = by_action.get(p["action"], 0) + 1
    return {
        "catalog_version": cat["version"],
        "baseline": cat["baseline"],
        "claims": len(cat["claims"]),
        "profiles": len(cat["profiles"]),
        "topics": cat["topics"],
        "stages": cat["stages"],
        "profiles_by_action": by_action,
    }
