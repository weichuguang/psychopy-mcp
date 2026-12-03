"""Path, name and file safety. Every path must sit under an allowed root."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from .config import Settings


class SecurityError(ValueError):
    """Raised when a request violates a safety constraint."""

    def __init__(self, code: str, message: str, hint: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
FORBIDDEN_PARTS = {"", ".", ".."}


def safe_name(value: str, label: str = "name") -> str:
    text = str(value or "").strip()
    if not SAFE_NAME.match(text) or text in FORBIDDEN_PARTS:
        raise SecurityError(
            "BAD_NAME",
            f"{label} must match [A-Za-z0-9][A-Za-z0-9._-]{{0,63}}: {value!r}",
            "Use letters, digits, dot, underscore or hyphen; do not use path separators.",
        )
    return text


def safe_run_id(value: str) -> str:
    text = str(value or "").strip()
    if not SAFE_RUN_ID.match(text) or text in FORBIDDEN_PARTS:
        raise SecurityError(
            "BAD_RUN_ID",
            f"run_id must match [A-Za-z0-9][A-Za-z0-9._-]{{0,127}}: {value!r}",
        )
    return text


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _roots(settings: Settings) -> list[Path]:
    roots = [Path(os.path.realpath(str(r))) for r in settings.paths.allowed_input_roots]
    roots.append(Path(os.path.realpath(str(settings.paths.output_root))))
    # de-duplicate while preserving order
    seen: set[str] = set()
    out: list[Path] = []
    for root in roots:
        key = str(root).lower()
        if key not in seen:
            seen.add(key)
            out.append(root)
    return out


def _check_under(path: Path, roots: Iterable[Path], code: str, what: str) -> Path:
    resolved = Path(os.path.realpath(str(path)))
    for root in roots:
        if _is_within(resolved, root):
            return resolved
    raise SecurityError(
        code,
        f"{what} is outside the allowed roots: {resolved}",
        "Allowed roots: " + "; ".join(str(r) for r in roots),
    )


def resolve_input_path(
    path_str: str,
    settings: Settings,
    *,
    suffixes: frozenset[str] | None = None,
    must_exist: bool = True,
) -> Path:
    if not path_str or not str(path_str).strip():
        raise SecurityError("EMPTY_PATH", "path must not be empty")
    raw = Path(str(path_str)).expanduser()
    if not raw.is_absolute():
        raise SecurityError(
            "RELATIVE_PATH",
            f"path must be absolute: {path_str}",
            "Pass an absolute path under one of the configured allowed roots.",
        )
    resolved = _check_under(raw, _roots(settings), "PATH_NOT_ALLOWED", "Path")
    if must_exist and not resolved.exists():
        raise SecurityError("FILE_NOT_FOUND", f"Path not found: {resolved}")
    if suffixes is not None and resolved.suffix.lower() not in suffixes:
        raise SecurityError(
            "UNSUPPORTED_FORMAT",
            f"Unsupported format: {resolved.suffix}. Allowed: {', '.join(sorted(suffixes))}",
        )
    return resolved


def resolve_output_dir(
    path_str: str,
    settings: Settings,
    *,
    create: bool = True,
) -> Path:
    if not path_str or not str(path_str).strip():
        raise SecurityError("EMPTY_PATH", "path must not be empty")
    raw = Path(str(path_str)).expanduser()
    if not raw.is_absolute():
        raise SecurityError("RELATIVE_PATH", f"path must be absolute: {path_str}")
    root = Path(os.path.realpath(str(settings.paths.output_root)))
    resolved = _check_under(raw, [root], "OUTPUT_NOT_ALLOWED", "Output path")
    if create:
        resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def resolve_project_path(
    project_path: str,
    settings: Settings,
    *,
    must_exist: bool = True,
) -> Path:
    p = resolve_input_path(project_path, settings, must_exist=must_exist)
    if must_exist:
        if not p.is_dir():
            raise SecurityError("NOT_A_PROJECT", f"Not a directory: {p}")
        if not (p / "project.json").is_file():
            raise SecurityError(
                "NOT_A_PROJECT",
                f"Directory has no project.json: {p}",
                "Use psychopy_create_experiment_project first.",
            )
    return p


def resolve_run_dir(project_path: Path, run_id: str) -> Path:
    safe_run_id(run_id)
    run_dir = project_path / "runs" / run_id
    runs_root = (project_path / "runs").resolve()
    if not _is_within(run_dir.resolve(), runs_root):
        raise SecurityError("BAD_RUN_ID", f"run_id escapes the runs directory: {run_id}")
    return run_dir


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as fh:
        fh.write(data)
    # On Windows, a concurrent reader can briefly hold the destination open
    # (WinError 5). Retry the atomic replace instead of failing the job.
    for _ in range(50):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.02)
    os.replace(tmp, path)


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    _atomic_write(path, text.encode(encoding))


def atomic_write_json(path: Path, payload: Any) -> None:
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def atomic_write_yaml(path: Path, payload: Any) -> None:
    atomic_write_text(
        path,
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, default_flow_style=False),
    )


def atomic_write_bytes(path: Path, payload: bytes) -> None:
    _atomic_write(path, payload)


def read_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def read_yaml(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or default
    except (OSError, yaml.YAMLError):
        return default


def require_confirmation(flag: bool, what: str) -> None:
    if not flag:
        raise SecurityError(
            "CONFIRMATION_REQUIRED",
            f"{what} requires explicit confirmation",
            "Set the confirmation flag only after the user has authorized this action.",
        )
