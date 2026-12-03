"""Experiment project creation, discovery and summarisation."""
from __future__ import annotations

import os
from pathlib import Path

from .. import __version__, envelope
from ..config import Settings
from ..schemas.experiment import PARADIGMS
from ..security import (
    SecurityError,
    atomic_write_json,
    atomic_write_text,
    read_json,
    read_yaml,
    resolve_input_path,
    safe_name,
    sha256_file,
)

PROJECT_FILE = "project.json"


def _project_marker(project_dir: Path) -> Path:
    return project_dir / PROJECT_FILE


def _tree(project_dir: Path, max_files: int = 120) -> list[dict]:
    out: list[dict] = []
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in sorted(dirs) if d not in {"__pycache__", ".git", ".venv"}]
        for name in sorted(files)[:max_files]:
            p = Path(root) / name
            try:
                stat = p.stat()
            except OSError:
                continue
            out.append(
                {
                    "path": str(p.relative_to(project_dir)),
                    "bytes": stat.st_size,
                    "sha256": sha256_file(p) if stat.st_size <= 5 * 1024 * 1024 else None,
                }
            )
            if len(out) >= max_files:
                return out
    return out


def create_project(
    settings: Settings,
    project_name: str,
    project_dir: str,
    experiment_type: str,
    description: str = "",
) -> dict:
    try:
        name = safe_name(project_name, "project_name")
        if experiment_type not in PARADIGMS:
            raise SecurityError(
                "BAD_PARADIGM",
                f"Unsupported experiment_type: {experiment_type}",
                "Supported: " + ", ".join(PARADIGMS),
            )
        target = resolve_input_path(project_dir, settings, must_exist=False)
        if target.exists():
            if not target.is_dir():
                raise SecurityError("PATH_EXISTS", f"project_dir is not a directory: {target}")
            if _project_marker(target).is_file():
                raise SecurityError(
                    "PROJECT_EXISTS",
                    f"An experiment project already exists at {target}",
                    "Choose a new directory; this tool never overwrites an existing project.",
                )
            if any(target.iterdir()):
                raise SecurityError(
                    "DIR_NOT_EMPTY",
                    f"project_dir is not empty: {target}",
                    "Choose a new or empty directory.",
                )
        target.mkdir(parents=True, exist_ok=True)
        for sub in ("stimuli", "scripts", "runs", "docs"):
            (target / sub).mkdir(exist_ok=True)

        marker = {
            "project_name": name,
            "experiment_type": experiment_type,
            "description": description,
            "schema_version": "1.0",
            "tool_version": __version__,
            "status": "initialised",
            "created_at": envelope.now_iso(),
        }
        atomic_write_json(_project_marker(target), marker)
        readme = (
            f"# {name}\n\n"
            f"- Paradigm: `{experiment_type}`\n"
            f"- Description: {description or '(none)'}\n"
            f"- Created by PsychoPy-MCP {__version__}\n\n"
            "Next steps: create `experiment.yaml`, generate `conditions.csv`, "
            "generate `scripts/experiment.py`, validate it, then prepare a run.\n"
        )
        atomic_write_text(target / "README.md", readme)
        return envelope.success(
            "create_experiment_project",
            {
                "project_name": name,
                "project_dir": str(target),
                "experiment_type": experiment_type,
                "structure": ["stimuli/", "scripts/", "runs/", "docs/", PROJECT_FILE, "README.md"],
            },
            artifact_list=[envelope.artifact(_project_marker(target), "project_metadata")],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="create_experiment_project")


def get_project(settings: Settings, project_path: str) -> dict:
    try:
        project = resolve_input_path(project_path, settings)
        if not project.is_dir():
            raise SecurityError("NOT_A_PROJECT", f"Not a directory: {project}")
        meta = read_json(_project_marker(project))
        if not meta:
            raise SecurityError("NOT_A_PROJECT", f"No valid project.json in {project}")
        config = read_yaml(project / "experiment.yaml") or {}
        conditions = project / "conditions.csv"
        script = project / "scripts" / "experiment.py"
        runs = project / "runs"
        run_dirs = [p.name for p in sorted(runs.iterdir()) if p.is_dir()] if runs.is_dir() else []
        return envelope.success(
            "get_experiment_project",
            {
                "metadata": meta,
                "project_path": str(project),
                "has_config": bool(config),
                "config_summary": {
                    "experiment_name": config.get("experiment_name"),
                    "experiment_type": config.get("experiment_type"),
                    "blocks": config.get("blocks"),
                    "trials_per_block": config.get("trials_per_block"),
                }
                if config
                else None,
                "has_conditions": conditions.is_file(),
                "conditions_bytes": conditions.stat().st_size if conditions.is_file() else 0,
                "has_script": script.is_file(),
                "script_bytes": script.stat().st_size if script.is_file() else 0,
                "runs": run_dirs,
                "tree": _tree(project),
            },
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="get_experiment_project")


def list_projects(settings: Settings, directory: str = "") -> dict:
    try:
        roots: list[Path]
        if directory:
            base = resolve_input_path(directory, settings)
            if not base.is_dir():
                raise SecurityError("NOT_A_DIRECTORY", f"Not a directory: {base}")
            roots = [base]
        else:
            roots = list(settings.paths.allowed_input_roots)
            roots.append(settings.paths.output_root)
        found: list[dict] = []
        for root in roots:
            if not root.is_dir():
                continue
            for marker in sorted(root.rglob(PROJECT_FILE)):
                if len(found) >= 200:
                    break
                meta = read_json(marker)
                if not meta:
                    continue
                found.append(
                    {
                        "project_path": str(marker.parent),
                        "project_name": meta.get("project_name"),
                        "experiment_type": meta.get("experiment_type"),
                        "status": meta.get("status"),
                        "created_at": meta.get("created_at"),
                    }
                )
        return envelope.success(
            "list_experiment_projects",
            {"count": len(found), "projects": found, "roots": [str(r) for r in roots]},
            warnings=[] if found else ["No experiment projects were found under the allowed roots."],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="list_experiment_projects")
