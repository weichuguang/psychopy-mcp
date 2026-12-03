"""Run specification schema."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RunSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    subject_id: str
    session_id: str = "001"
    run_number: str = "001"
    project_path: str
    script_path: str
    config_path: str
    conditions_path: str
    event_mapping_path: str = ""
    fullscreen: bool = False
    smoke: bool = False
    no_audio: bool = False
    authorized_at: str = ""
    created_at: str = ""
    config_sha256: str = ""
    script_sha256: str = ""
    conditions_sha256: str = ""
    seed: int = Field(ge=0)

    @field_validator("subject_id", "session_id", "run_number")
    @classmethod
    def _safe_parts(cls, value: str) -> str:
        text = str(value or "").strip()
        if not text or any(ch in text for ch in "\\/.."):
            raise ValueError(f"invalid run identifier part: {value!r}")
        return text
