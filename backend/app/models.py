from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


RecommendationLabel = Literal["Ready for removal", "Monitor", "High risk"]


class PatientSummary(BaseModel):
    patient_id: str
    name: str
    drain_duration_days: int
    current_output_ml: float
    output_trend: str
    infection_status: str
    complications: bool
    status: Literal["green", "yellow", "red"]
    last_updated: datetime


class RecommendationResult(BaseModel):
    patient_id: str
    label: RecommendationLabel
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: list[str]
    generated_at: datetime


class PatientDetail(PatientSummary):
    output_history: list[dict]
    vitals: dict
    infection_markers: dict


class LiveUpdateEvent(BaseModel):
    event: Literal["patient_update"] = "patient_update"
    patient: PatientDetail
    recommendation: RecommendationResult
