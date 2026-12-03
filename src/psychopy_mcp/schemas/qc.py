"""QC result schema."""
from __future__ import annotations

from pydantic import BaseModel, Field


class CheckItem(BaseModel):
    check: str
    status: str = "pass"  # pass | warning | fail | not_verified
    observed: str = ""
    expected: str = ""
    message: str = ""
    remedy: str = ""


class QCReport(BaseModel):
    overall: str = "pass"
    checks: list[CheckItem] = Field(default_factory=list)
    checks_not_performed: list[str] = Field(default_factory=list)
    summary: dict = Field(default_factory=dict)
