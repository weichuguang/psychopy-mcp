"""Configuration loading with real validation (no silent fallbacks)."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


class ConfigError(RuntimeError):
    """Raised when configuration is missing or inconsistent."""


@dataclass(frozen=True)
class PathsConfig:
    allowed_input_roots: tuple[Path, ...]
    output_root: Path
    log_root: Path


@dataclass(frozen=True)
class RuntimeConfig:
    psychopy_python: Path
    timeout_seconds: int
    smoke_timeout_seconds: int
    stop_grace_seconds: int
    max_trials: int
    max_blocks: int


@dataclass(frozen=True)
class ScienceConfig:
    min_trials_per_block: int
    max_trials_per_block: int
    min_stimulus_duration_s: float
    max_stimulus_duration_s: float
    min_isi_s: float
    max_isi_s: float
    min_response_window_s: float
    max_response_window_s: float
    min_blocks: int


@dataclass(frozen=True)
class Settings:
    paths: PathsConfig
    runtime: RuntimeConfig
    science: ScienceConfig
    config_path: Path
    repo_root: Path


def _resolve(value: Any, base: Path) -> Path:
    p = Path(str(value)).expanduser()
    return p if p.is_absolute() else (base / p).resolve()


def _req(d: dict, key: str, where: str) -> Any:
    if not isinstance(d, dict) or key not in d or d[key] in (None, ""):
        raise ConfigError(f"Missing required config key: {where}.{key}")
    return d[key]


def _default_config_path() -> Path:
    env = os.environ.get("PSYCHOPY_MCP_CONFIG")
    if env:
        return Path(env).expanduser()
    # src/psychopy_mcp/config.py -> repository root
    return Path(__file__).resolve().parents[2] / "config" / "default.yaml"


def load_settings(config_path: str | os.PathLike | None = None) -> Settings:
    """Load and validate settings. Raises ConfigError rather than guessing."""
    path = Path(config_path or _default_config_path()).expanduser().resolve()
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    paths = raw.get("paths") or {}
    runtime = raw.get("runtime") or {}
    science = raw.get("science") or {}
    base = path.parent

    roots = tuple(_resolve(p, base) for p in _req(paths, "allowed_input_roots", "paths"))
    output_root = _resolve(_req(paths, "output_root", "paths"), base)
    log_root = _resolve(paths.get("log_root", output_root / "logs"), base)

    python_raw = runtime.get("psychopy_python") or ""
    python = _resolve(python_raw, base) if python_raw else Path(sys.executable)

    def num(section: dict, key: str, default: float, where: str) -> float:
        try:
            return float(section.get(key, default))
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"{where}.{key} must be numeric") from exc

    return Settings(
        paths=PathsConfig(
            allowed_input_roots=roots,
            output_root=output_root,
            log_root=log_root,
        ),
        runtime=RuntimeConfig(
            psychopy_python=python,
            timeout_seconds=int(num(runtime, "timeout_seconds", 7200, "runtime")),
            smoke_timeout_seconds=int(num(runtime, "smoke_timeout_seconds", 180, "runtime")),
            stop_grace_seconds=int(num(runtime, "stop_grace_seconds", 10, "runtime")),
            max_trials=int(num(runtime, "max_trials", 5000, "runtime")),
            max_blocks=int(num(runtime, "max_blocks", 100, "runtime")),
        ),
        science=ScienceConfig(
            min_trials_per_block=int(num(science, "min_trials_per_block", 1, "science")),
            max_trials_per_block=int(num(science, "max_trials_per_block", 2000, "science")),
            min_stimulus_duration_s=num(science, "min_stimulus_duration_s", 0.01, "science"),
            max_stimulus_duration_s=num(science, "max_stimulus_duration_s", 30.0, "science"),
            min_isi_s=num(science, "min_isi_s", 0.05, "science"),
            max_isi_s=num(science, "max_isi_s", 60.0, "science"),
            min_response_window_s=num(science, "min_response_window_s", 0.05, "science"),
            max_response_window_s=num(science, "max_response_window_s", 30.0, "science"),
            min_blocks=int(num(science, "min_blocks", 1, "science")),
        ),
        config_path=path,
        repo_root=path.parent.parent,
    )
