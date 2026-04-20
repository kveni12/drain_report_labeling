from __future__ import annotations

from datetime import datetime

from .models import RecommendationResult


def _status_from_label(label: str) -> str:
    if label == "Ready for removal":
        return "green"
    if label == "High risk":
        return "red"
    return "yellow"


def get_recommendation(patient: dict) -> RecommendationResult:
    output_values = [point["value"] for point in patient["output_history"][-3:]]
    if len(output_values) < 2:
        trend = "stable"
    else:
        trend = "down" if output_values[-1] < output_values[0] else "up"

    low_output = patient["current_output_ml"] <= 20
    long_enough = patient["drain_duration_days"] >= 4
    infection_ok = (
        patient["infection_markers"]["wbc"] < 11
        and patient["infection_markers"]["temperature_c"] < 38
        and patient["infection_markers"]["crp"] < 10
    )
    no_complications = not patient["complications"]

    rationale: list[str] = []
    risk_points = 0

    if low_output and trend == "down":
        rationale.append("Drain output is low and decreasing.")
    else:
        risk_points += 1
        rationale.append("Drain output is not yet low/downward.")

    if long_enough:
        rationale.append("Drain duration threshold met.")
    else:
        risk_points += 1
        rationale.append("Drain duration is still short.")

    if infection_ok:
        rationale.append("Infection markers are controlled.")
    else:
        risk_points += 2
        rationale.append("Infection markers remain elevated.")

    if no_complications:
        rationale.append("No active complication flags.")
    else:
        risk_points += 2
        rationale.append("Complication flag is active.")

    if risk_points <= 1:
        label = "Ready for removal"
        confidence = 0.85
    elif risk_points >= 4:
        label = "High risk"
        confidence = 0.82
    else:
        label = "Monitor"
        confidence = 0.68

    return RecommendationResult(
        patient_id=patient["patient_id"],
        label=label,
        confidence=confidence,
        rationale=rationale,
        generated_at=datetime.utcnow(),
    )


def status_color_from_patient(patient: dict) -> str:
    rec = get_recommendation(patient)
    return _status_from_label(rec.label)
