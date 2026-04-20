from __future__ import annotations

import asyncio
import random
from datetime import datetime
from typing import Awaitable, Callable

from .recommendation import get_recommendation
from .websocket_manager import ConnectionManager


UpdateHook = Callable[[str], Awaitable[None]]


async def run_patient_simulator(
    patient: dict, manager: ConnectionManager, on_update: UpdateHook | None = None
) -> None:
    # Each patient updates at a different cadence for realistic staggered streams.
    while True:
        await asyncio.sleep(random.uniform(1.5, 5.0))

        drift = random.uniform(-6.0, 4.0)
        next_output = max(0.0, patient["current_output_ml"] + drift)
        patient["current_output_ml"] = round(next_output, 1)

        patient["drain_duration_days"] = max(
            patient["drain_duration_days"],
            patient["drain_duration_days"] + (1 if random.random() < 0.03 else 0),
        )

        current_temp = patient["infection_markers"]["temperature_c"]
        current_wbc = patient["infection_markers"]["wbc"]
        current_crp = patient["infection_markers"]["crp"]

        patient["infection_markers"]["temperature_c"] = round(max(36.0, min(39.5, current_temp + random.uniform(-0.2, 0.25))), 1)
        patient["infection_markers"]["wbc"] = round(max(5.0, min(18.0, current_wbc + random.uniform(-0.6, 0.8))), 1)
        patient["infection_markers"]["crp"] = round(max(1.0, min(30.0, current_crp + random.uniform(-0.8, 1.0))), 1)
        patient["vitals"]["temperature_c"] = patient["infection_markers"]["temperature_c"]

        if random.random() < 0.05:
            patient["complications"] = not patient["complications"]

        now = datetime.utcnow().isoformat()
        patient["last_updated"] = datetime.utcnow()
        patient["output_history"].append({"time": now, "value": patient["current_output_ml"]})
        patient["output_history"] = patient["output_history"][-30:]

        recommendation = get_recommendation(patient)

        await manager.broadcast_json(
            {
                "event": "patient_update",
                "patient": {
                    **patient,
                    "last_updated": patient["last_updated"].isoformat(),
                    "infection_status": "Elevated"
                    if (
                        patient["infection_markers"]["wbc"] >= 11
                        or patient["infection_markers"]["temperature_c"] >= 38
                        or patient["infection_markers"]["crp"] >= 10
                    )
                    else "Controlled",
                    "status": (
                        "green"
                        if recommendation.label == "Ready for removal"
                        else "red" if recommendation.label == "High risk" else "yellow"
                    ),
                    "output_trend": _compute_trend(patient),
                },
                "recommendation": recommendation.model_dump(),
            }
        )
        if on_update is not None:
            await on_update(patient["patient_id"])


def _compute_trend(patient: dict) -> str:
    points = patient["output_history"][-3:]
    if len(points) < 2:
        return "stable"

    first = points[0]["value"]
    last = points[-1]["value"]

    if last < first - 3:
        return "down"
    if last > first + 3:
        return "up"
    return "stable"
