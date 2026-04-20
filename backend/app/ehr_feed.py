from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

import pandas as pd


UpdateCallback = Callable[[str], Awaitable[None]]


class EHRFeedState(dict):
    last_pull_at: str | None
    last_file_mtime: float | None
    processed_rows: int
    source: str


def _to_bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _to_float(value: Any, default: float) -> float:
    try:
        if pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def _apply_update(patient: dict, row: dict[str, Any]) -> None:
    output_ml = _to_float(row.get("output_ml"), patient["current_output_ml"])
    wbc = _to_float(row.get("wbc"), patient["infection_markers"]["wbc"])
    crp = _to_float(row.get("crp"), patient["infection_markers"]["crp"])
    temp_c = _to_float(row.get("temp_c"), patient["infection_markers"]["temperature_c"])
    duration_days = int(_to_float(row.get("duration_days"), patient["drain_duration_days"]))
    complications = _to_bool(row.get("complications")) if row.get("complications") is not None else patient["complications"]

    ts = row.get("timestamp")
    if ts:
        try:
            last_updated = pd.to_datetime(ts).to_pydatetime()
        except Exception:
            last_updated = datetime.utcnow()
    else:
        last_updated = datetime.utcnow()

    patient["current_output_ml"] = round(max(0.0, output_ml), 1)
    patient["drain_duration_days"] = max(1, duration_days)
    patient["infection_markers"]["wbc"] = round(max(0.0, wbc), 1)
    patient["infection_markers"]["crp"] = round(max(0.0, crp), 1)
    patient["infection_markers"]["temperature_c"] = round(max(35.0, temp_c), 1)
    patient["vitals"]["temperature_c"] = patient["infection_markers"]["temperature_c"]
    patient["complications"] = complications
    patient["last_updated"] = last_updated

    patient["output_history"].append({"time": last_updated.isoformat(), "value": patient["current_output_ml"]})
    patient["output_history"] = patient["output_history"][-40:]


async def pull_ehr_feed_loop(
    data_dir: str,
    patient_lookup: dict[str, dict],
    broadcast_update: UpdateCallback,
    state: dict,
    poll_seconds: float = 3.0,
) -> None:
    feed_path = Path(data_dir) / "ehr_feed.csv"

    while True:
        await asyncio.sleep(poll_seconds)

        state["last_pull_at"] = datetime.utcnow().isoformat()
        state["source"] = str(feed_path)

        if not feed_path.exists():
            continue

        mtime = feed_path.stat().st_mtime
        if state.get("last_file_mtime") is not None and mtime <= state["last_file_mtime"]:
            continue

        try:
            df = pd.read_csv(feed_path)
        except Exception:
            continue

        if "patient_id" not in df.columns:
            state["last_file_mtime"] = mtime
            continue

        df = df.sort_values(by=[c for c in ["timestamp"] if c in df.columns] or ["patient_id"])

        touched: set[str] = set()
        for _, row in df.iterrows():
            patient_id = str(row.get("patient_id", "")).strip()
            if not patient_id or patient_id not in patient_lookup:
                continue

            patient = patient_lookup[patient_id]
            _apply_update(patient, row.to_dict())
            touched.add(patient_id)

        state["processed_rows"] = int(len(df.index))
        state["last_file_mtime"] = mtime

        for patient_id in touched:
            await broadcast_update(patient_id)
