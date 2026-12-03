from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from psychopy_mcp.config import load_settings
from psychopy_mcp.server import Tools


@pytest.fixture()
def workspace(tmp_path: Path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "outputs").mkdir()
    cfg = {
        "paths": {
            "allowed_input_roots": [str(root)],
            "output_root": str(root / "outputs"),
            "log_root": str(root / "outputs" / "logs"),
        },
        "runtime": {
            "psychopy_python": sys.executable,
            "timeout_seconds": 600,
            "smoke_timeout_seconds": 180,
            "stop_grace_seconds": 5,
            "max_trials": 5000,
            "max_blocks": 100,
        },
        "science": {
            "min_trials_per_block": 1,
            "max_trials_per_block": 2000,
            "min_stimulus_duration_s": 0.01,
            "max_stimulus_duration_s": 30.0,
            "min_isi_s": 0.05,
            "max_isi_s": 60.0,
            "min_response_window_s": 0.05,
            "max_response_window_s": 30.0,
            "min_blocks": 1,
        },
    }
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    settings = load_settings(cfg_path)
    return settings, root


@pytest.fixture()
def api(workspace):
    settings, _root = workspace
    return Tools(settings)


@pytest.fixture()
def project(api, workspace):
    _settings, root = workspace
    path = root / "projects" / "oddball"
    out = api.create_project("oddball", str(path), "auditory_oddball", "test project")
    assert out["success"], out
    out = api.create_config(
        str(path), "Test oddball", "auditory_oddball",
        description="unit-test experiment",
        parameters={"standard_frequency_hz": 500, "deviant_frequency_hz": 1500,
                    "standard_probability": 0.8, "deviant_probability": 0.2},
        timing={"stimulus_duration_s": 0.1, "isi_min_s": 0.2, "isi_max_s": 0.25,
                "response_window_s": 0.5},
        randomization={"seed": 12345},
        blocks=2, trials_per_block=10,
    )
    assert out["success"], out
    out = api.conditions(str(path))
    assert out["success"], out
    out = api.generate_script(str(path), overwrite=True)
    assert out["success"], out
    return path
