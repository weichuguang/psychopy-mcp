"""Stimulus material generation and manifesting.

Only real files are described.  The server never guesses the content of a
stimulus file supplied by the user.
"""
from __future__ import annotations

import csv
import math
import wave
from pathlib import Path

import numpy as np

from .. import envelope
from ..config import Settings
from ..security import (
    SecurityError,
    atomic_write_json,
    read_yaml,
    resolve_input_path,
    resolve_project_path,
    sha256_file,
)

SAMPLE_RATE = 44100


def _tone(project: Path, frequency_hz: float, duration_s: float, amplitude: float = 0.6) -> Path:
    """Write a ramped 16-bit mono sine wave; idempotent."""
    freq = int(round(float(frequency_hz)))
    path = project / "stimuli" / f"tone_{freq}Hz.wav"
    if path.is_file():
        return path
    n = max(1, int(round(SAMPLE_RATE * float(duration_s))))
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    wave_data = np.sin(2.0 * math.pi * freq * t) * float(amplitude)
    # 5 ms raised-cosine ramps to avoid clicks at onset/offset
    ramp = min(int(SAMPLE_RATE * 0.005), n // 2)
    if ramp > 0:
        window = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, ramp))
        wave_data[:ramp] *= window
        wave_data[-ramp:] *= window[::-1]
    pcm = np.clip(wave_data * 32767.0, -32768, 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    return path


def ensure_stimuli(project: Path, config: dict) -> list[Path]:
    """Create the stimulus files that are fully determined by the config."""
    etype = config.get("experiment_type")
    if etype != "auditory_oddball":
        return []
    p = config.get("parameters", {})
    dur = float(config.get("timing", {}).get("stimulus_duration_s", 0.1))
    amp = float(p.get("tone_amplitude", 0.6))
    return [
        _tone(project, p["standard_frequency_hz"], dur, amp),
        _tone(project, p["deviant_frequency_hz"], dur, amp),
    ]


def _image_info(path: Path) -> dict:
    try:
        from PIL import Image

        with Image.open(path) as img:
            return {"width": img.width, "height": img.height, "mode": img.mode}
    except Exception:
        return {}


def build_manifest(project: Path, config: dict) -> dict:
    ensure_stimuli(project, config)
    stimuli_dir = project / "stimuli"
    files: list[dict] = []
    for path in sorted(stimuli_dir.rglob("*")):
        if not path.is_file():
            continue
        item = {
            "stimulus_id": path.stem,
            "path": str(path.relative_to(project)),
            "relative_path": str(path.relative_to(project)),
            "file_type": path.suffix.lower().lstrip(".") or "unknown",
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
            "conditions": [],
            "presentation": {},
        }
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"}:
            item["image"] = _image_info(path)
        files.append(item)

    conditions = project / "conditions.csv"
    if conditions.is_file():
        with conditions.open("r", encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        by_id = {f["stimulus_id"]: f for f in files}
        for row in rows:
            stim = str(row.get("stimulus", "")).strip()
            if not stim:
                continue
            # Match by stem, by relative path, or by the configured tone frequency.
            target = by_id.get(Path(stim).stem)
            if target is None:
                target = next((f for f in files if f["relative_path"].replace("\\", "/") == stim.replace("\\", "/")), None)
            if target is None and str(row.get("frequency_hz", "")).strip():
                freq = int(float(row["frequency_hz"]))
                target = by_id.get(f"tone_{freq}Hz")
            if target is not None:
                cond = str(row.get("condition", ""))
                if cond and cond not in target["conditions"]:
                    target["conditions"].append(cond)
                target["presentation"] = {
                    "stimulus_duration_s": row.get("stimulus_duration_s"),
                    "isi_s": row.get("isi_s"),
                }
    return {
        "stimuli_dir": str(stimuli_dir),
        "count": len(files),
        "files": files,
        "notes": [
            "Only files that exist under stimuli/ are listed.",
            "SHA-256 is computed from the bytes actually on disk.",
        ],
    }


def generate_manifest(settings: Settings, project_path: str) -> dict:
    try:
        project = resolve_project_path(project_path, settings)
        config = read_yaml(project / "experiment.yaml")
        if not config:
            raise SecurityError("CONFIG_NOT_FOUND", f"No experiment.yaml in {project}")
        manifest = build_manifest(project, config)
        manifest_path = project / "stimulus_manifest.json"
        csv_path = project / "stimulus_manifest.csv"
        atomic_write_json(manifest_path, manifest)
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                ["stimulus_id", "relative_path", "file_type", "bytes", "sha256", "conditions"]
            )
            for f in manifest["files"]:
                writer.writerow(
                    [
                        f["stimulus_id"],
                        f["relative_path"],
                        f["file_type"],
                        f["bytes"],
                        f["sha256"],
                        ";".join(f["conditions"]),
                    ]
                )
        return envelope.success(
            "generate_stimulus_manifest",
            manifest,
            warnings=[] if manifest["files"] else ["No stimulus files were found under stimuli/."],
            artifact_list=[
                envelope.artifact(manifest_path, "stimulus_manifest_json"),
                envelope.artifact(csv_path, "stimulus_manifest_csv"),
            ],
        )
    except SecurityError as exc:
        return envelope.failure(exc.code, exc.message, hint=exc.hint, action="generate_stimulus_manifest")


def resolve_stimulus_dir(settings: Settings, project_path: str, stimuli_dir: str = "") -> Path:
    project = resolve_project_path(project_path, settings)
    if not stimuli_dir:
        return project / "stimuli"
    target = resolve_input_path(stimuli_dir, settings)
    if not target.is_dir():
        raise SecurityError("NOT_A_DIRECTORY", f"Not a directory: {target}")
    return target
