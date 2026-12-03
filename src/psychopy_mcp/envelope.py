"""Uniform JSON envelope shared by every tool.

`success` states only that the requested operation completed.  It never means
that the experiment or its scientific interpretation is valid.
"""
from __future__ import annotations

import datetime as _dt
import platform
import sys
from collections.abc import Iterable
from pathlib import Path

from . import __version__
from .security import sha256_file

DEFAULT_LIMITS = [
    "success=true means the operation completed; it does not mean the experimental design or result is scientifically valid.",
    "PsychoPy software timestamps are not independently verified physical stimulus-onset times; hardware timing requires external validation.",
]

DEFAULT_PROVENANCE = {
    "tool": "psychopy-mcp",
    "version": __version__,
    "python": sys.version.split()[0],
    "platform": platform.platform(),
}


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def provenance(extra: dict | None = None) -> dict:
    data = dict(DEFAULT_PROVENANCE)
    data["generated_at"] = now_iso()
    if extra:
        data.update(extra)
    return data


def runtime(wall_seconds: float | None = None, run_dir: str | None = None) -> dict:
    return {"wall_seconds": wall_seconds, "run_dir": run_dir}


def artifact(path: str | Path, kind: str) -> dict:
    p = Path(path)
    return {
        "path": str(p),
        "kind": kind,
        "bytes": p.stat().st_size if p.is_file() else 0,
        "sha256": sha256_file(p) if p.is_file() else None,
    }


def artifacts(items: Iterable[tuple[str | Path, str]]) -> list[dict]:
    return [artifact(path, kind) for path, kind in items]


def success(
    action: str,
    result: dict | None = None,
    *,
    warnings: list[str] | None = None,
    artifact_list: list[dict] | None = None,
    provenance_data: dict | None = None,
    runtime_data: dict | None = None,
    interpretation_limits: list[str] | None = None,
) -> dict:
    return {
        "success": True,
        "action": action,
        "result": result or {},
        "warnings": list(warnings or []),
        "errors": [],
        "artifacts": list(artifact_list or []),
        "provenance": provenance(provenance_data),
        "runtime": runtime_data or runtime(),
        "interpretation_limits": list(interpretation_limits or DEFAULT_LIMITS),
    }


def failure(
    code: str,
    message: str,
    *,
    hint: str | None = None,
    action: str | None = None,
    extra_errors: list[dict] | None = None,
    provenance_data: dict | None = None,
) -> dict:
    errors = [{"code": code, "message": message, "hint": hint}]
    if extra_errors:
        errors.extend(extra_errors)
    return {
        "success": False,
        "action": action,
        "result": {},
        "warnings": [],
        "errors": errors,
        "artifacts": [],
        "provenance": provenance(provenance_data),
        "runtime": runtime(0.0, None),
        "interpretation_limits": [],
    }
