"""Experiment configuration schema and paradigm defaults."""
from __future__ import annotations

import copy
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Paradigm = Literal[
    "auditory_oddball",
    "visual_oddball",
    "stroop",
    "go_nogo",
    "nback",
]

PARADIGMS: tuple[str, ...] = (
    "auditory_oddball",
    "visual_oddball",
    "stroop",
    "go_nogo",
    "nback",
)


class TimingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stimulus_duration_s: float = Field(gt=0)
    isi_min_s: float = Field(gt=0)
    isi_max_s: float = Field(gt=0)
    response_window_s: float = Field(gt=0)

    @field_validator("isi_max_s")
    @classmethod
    def _isi_order(cls, value: float, info):
        low = info.data.get("isi_min_s")
        if low is not None and value < low:
            raise ValueError("isi_max_s must be >= isi_min_s")
        return value


class RandomizationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seed: int = Field(ge=0, le=2**32 - 1)
    method: str = "within_block"
    constraints: dict[str, Any] = Field(default_factory=dict)


class ResponseConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    required: bool = True
    keys: list[str] = Field(default_factory=lambda: ["space"])
    correct_key: str = "space"
    response_condition: str = "deviant"


class OutputConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_interface: str = "file"
    lsl_stream_name: str = "PsychoPy-MCP"
    serial_port: str = ""
    serial_baudrate: int = 115200
    parallel_address: int = 0
    fullscreen: bool = False
    window_size: list[int] = Field(default_factory=lambda: [1024, 768])
    background_color: str = "black"


class ExperimentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    experiment_name: str = Field(min_length=1, max_length=120)
    experiment_type: Paradigm
    description: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    timing: TimingConfig
    randomization: RandomizationConfig
    response: ResponseConfig
    output: OutputConfig = Field(default_factory=OutputConfig)
    events: dict[str, int]
    blocks: int = Field(ge=1)
    trials_per_block: int = Field(ge=1)
    version: str = "0.1.0"
    created_at: str = ""

    @field_validator("events")
    @classmethod
    def _event_codes(cls, value: dict[str, int]) -> dict[str, int]:
        if not value:
            raise ValueError("events must not be empty")
        codes: set[int] = set()
        for name, code in value.items():
            if not isinstance(name, str) or not name or not name.replace("_", "").isalnum():
                raise ValueError(f"invalid event name: {name!r}")
            if not isinstance(code, int) or not (0 <= code <= 255):
                raise ValueError(f"event code for {name} must be an integer in [0, 255]")
            if code in codes:
                raise ValueError(f"duplicate event code: {code}")
            codes.add(code)
        return value


# ---------------------------------------------------------------------------
# Paradigm defaults.  Only paradigm-specific parameters live here; shared
# timing, randomization and response settings live in their own sections.
# ---------------------------------------------------------------------------
PARADIGM_DEFAULTS: dict[str, dict[str, Any]] = {
    "auditory_oddball": {
        "standard_frequency_hz": 500.0,
        "deviant_frequency_hz": 1500.0,
        "standard_probability": 0.8,
        "deviant_probability": 0.2,
        "tone_amplitude": 0.6,
        "max_consecutive_deviants": 3,
    },
    "visual_oddball": {
        "standard_shape": "circle",
        "deviant_shape": "square",
        "standard_color": "blue",
        "deviant_color": "orange",
        "standard_size": 0.15,
        "deviant_size": 0.18,
        "standard_probability": 0.8,
        "deviant_probability": 0.2,
        "max_consecutive_deviants": 3,
    },
    "stroop": {
        "colors": ["red", "green", "blue", "yellow"],
        "words": ["RED", "GREEN", "BLUE", "YELLOW"],
        "color_rgb": {
            "red": [1.0, 0.0, 0.0],
            "green": [0.0, 0.65, 0.0],
            "blue": [0.0, 0.0, 1.0],
            "yellow": [1.0, 0.85, 0.0],
        },
        "congruent_probability": 0.5,
        "max_consecutive_incongruent": 4,
        "font_height": 0.12,
    },
    "go_nogo": {
        "go_probability": 0.7,
        "nogo_probability": 0.3,
        "go_shape": "circle",
        "nogo_shape": "square",
        "go_color": "green",
        "nogo_color": "red",
        "shape_size": 0.15,
        "max_consecutive_nogo": 3,
    },
    "nback": {
        "n_level": 2,
        "letters": ["A", "B", "C", "D", "E", "F", "G", "H"],
        "match_probability": 0.3,
        "font_height": 0.15,
    },
}

DEFAULT_EVENTS: dict[str, dict[str, int]] = {
    "auditory_oddball": {
        "STD_ONSET": 1,
        "DEV_ONSET": 2,
        "RESPONSE": 3,
        "BLOCK_START": 10,
        "BLOCK_END": 20,
    },
    "visual_oddball": {
        "STD_ONSET": 1,
        "DEV_ONSET": 2,
        "RESPONSE": 3,
        "BLOCK_START": 10,
        "BLOCK_END": 20,
    },
    "stroop": {
        "CONGRUENT_ONSET": 1,
        "INCONGRUENT_ONSET": 2,
        "RESPONSE": 3,
        "BLOCK_START": 10,
        "BLOCK_END": 20,
    },
    "go_nogo": {
        "GO_ONSET": 1,
        "NOGO_ONSET": 2,
        "RESPONSE": 3,
        "BLOCK_START": 10,
        "BLOCK_END": 20,
    },
    "nback": {
        "TARGET_ONSET": 1,
        "NONTARGET_ONSET": 2,
        "RESPONSE": 3,
        "BLOCK_START": 10,
        "BLOCK_END": 20,
    },
}

DEFAULT_RESPONSE_CONDITION = {
    "auditory_oddball": "deviant",
    "visual_oddball": "deviant",
    "stroop": "all",
    "go_nogo": "go",
    "nback": "target",
}

DEFAULT_TIMING = {
    "auditory_oddball": (0.10, 0.80, 1.00, 1.20),
    "visual_oddball": (0.20, 0.80, 1.00, 1.20),
    "stroop": (1.50, 1.00, 1.20, 2.00),
    "go_nogo": (0.30, 0.70, 0.90, 1.00),
    "nback": (0.50, 2.00, 2.20, 1.50),
}


def default_parameters(experiment_type: str) -> dict[str, Any]:
    return copy.deepcopy(PARADIGM_DEFAULTS[experiment_type])


def default_events(experiment_type: str) -> dict[str, int]:
    return dict(DEFAULT_EVENTS[experiment_type])


def default_timing(experiment_type: str) -> dict[str, float]:
    dur, isi_lo, isi_hi, rw = DEFAULT_TIMING[experiment_type]
    return {
        "stimulus_duration_s": dur,
        "isi_min_s": isi_lo,
        "isi_max_s": isi_hi,
        "response_window_s": rw,
    }


def default_response(experiment_type: str) -> dict[str, Any]:
    cond = DEFAULT_RESPONSE_CONDITION[experiment_type]
    keys = ["space"]
    if experiment_type == "stroop":
        keys = ["r", "g", "b", "y"]
    return {
        "required": True,
        "keys": keys,
        "correct_key": "" if experiment_type == "stroop" else "space",
        "response_condition": cond,
    }
