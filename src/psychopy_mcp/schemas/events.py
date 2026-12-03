"""Event mapping and event-output schemas."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, field_validator


class EventMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    events: dict[str, int]
    device_interface: str = "file"
    description: str = ""

    @field_validator("events")
    @classmethod
    def _valid_events(cls, value: dict[str, int]) -> dict[str, int]:
        if not value:
            raise ValueError("events must not be empty")
        seen_codes: set[int] = set()
        for name, code in value.items():
            if not name or not name.replace("_", "").isalnum():
                raise ValueError(f"invalid event name: {name!r}")
            if not isinstance(code, int) or not (0 <= code <= 255):
                raise ValueError(f"event code for {name} must be an integer in [0, 255]")
            if code in seen_codes:
                raise ValueError(f"duplicate event code: {code}")
            seen_codes.add(code)
        return value


class EventOutputConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interface: str = "file"
    lsl_stream_name: str = "PsychoPy-MCP"
    lsl_stream_type: str = "Markers"
    serial_port: str = ""
    serial_baudrate: int = 115200
    parallel_address: int = 0
    pulse_width_ms: float = 10.0
    enabled: bool = True
