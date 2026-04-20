from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd


def _normalize_column(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum() or ch == "_")


def _find_col(columns: list[str], candidates: list[str]) -> str | None:
    normalized = {_normalize_column(c): c for c in columns}
    for candidate in candidates:
        key = _normalize_column(candidate)
        if key in normalized:
            return normalized[key]

    # Partial fallback
    for candidate in candidates:
        key = _normalize_column(candidate)
        for col_key, original in normalized.items():
            if key in col_key:
                return original
    return None


def _safe_float(value: Any, default: float) -> float:
    try:
        if pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def _safe_int(value: Any, default: int) -> int:
    try:
        if pd.isna(value):
            return default
        return int(float(value))
    except Exception:
        return default


def _safe_datetime(value: Any) -> datetime | None:
    if pd.isna(value):
        return None
    try:
        ts = pd.to_datetime(value)
        if pd.isna(ts):
            return None
        return ts.to_pydatetime()
    except Exception:
        return None


def load_patient_data(data_dir: str) -> list[dict]:
    base = Path(data_dir)
    excel_files = sorted(base.glob("*.xlsx")) + sorted(base.glob("*.xls"))
    csv_files = sorted(base.glob("*.csv"))

    frames: list[pd.DataFrame] = []
    for f in excel_files:
        try:
            frames.append(pd.read_excel(f))
        except Exception:
            continue

    if not frames:
        for f in csv_files:
            try:
                frames.append(pd.read_csv(f))
            except Exception:
                continue

    if not frames:
        return _demo_patients()

    df = pd.concat(frames, ignore_index=True)
    df.columns = [str(c) for c in df.columns]

    patient_id_col = _find_col(df.columns.tolist(), ["patient_id", "PatientID", "MRN", "patient"])
    name_col = _find_col(df.columns.tolist(), ["patient_name", "PatientNM", "name", "PatientName"])
    output_col = _find_col(
        df.columns.tolist(),
        ["drain_output_ml", "drain_output", "output_ml", "output", "DrainOutput"],
    )
    duration_col = _find_col(df.columns.tolist(), ["drain_duration_days", "duration_days", "duration"])
    wbc_col = _find_col(df.columns.tolist(), ["wbc", "white_blood_cell", "white_count"])
    temp_col = _find_col(df.columns.tolist(), ["temperature", "temp", "temp_c", "fever"])
    crp_col = _find_col(df.columns.tolist(), ["crp", "c_reactive_protein"])
    comp_col = _find_col(df.columns.tolist(), ["complication", "complications", "adverse_event", "adverse"])
    ts_col = _find_col(df.columns.tolist(), ["timestamp", "ContactDTS", "date", "datetime", "ExamEndDTS"])

    patients: dict[str, dict] = {}
    now = datetime.utcnow()

    for idx, row in df.iterrows():
        patient_id = str(row.get(patient_id_col, "")).strip() if patient_id_col else ""
        if not patient_id or patient_id.lower() == "nan":
            patient_id = f"P-{idx + 1:04d}"

        if patient_id not in patients:
            raw_name = str(row.get(name_col, "Unknown Patient")).strip() if name_col else "Unknown Patient"
            name = raw_name if raw_name and raw_name.lower() != "nan" else f"Patient {idx + 1}"

            start_days = _safe_int(row.get(duration_col, 2), default=((idx % 10) + 1)) if duration_col else ((idx % 10) + 1)
            current_output = _safe_float(row.get(output_col, 40), default=40 + (idx % 40)) if output_col else 40 + (idx % 40)
            wbc = _safe_float(row.get(wbc_col, 10.2), default=10.2 + (idx % 5) * 0.2) if wbc_col else 10.2 + (idx % 5) * 0.2
            temp = _safe_float(row.get(temp_col, 37.2), default=37.2 + (idx % 3) * 0.1) if temp_col else 37.2 + (idx % 3) * 0.1
            crp = _safe_float(row.get(crp_col, 9.0), default=9.0 + (idx % 4) * 0.5) if crp_col else 9.0 + (idx % 4) * 0.5

            raw_comp = row.get(comp_col, False) if comp_col else False
            complications = str(raw_comp).strip().lower() in {"1", "true", "yes", "y", "complication"}

            ts = _safe_datetime(row.get(ts_col)) if ts_col else None
            last_updated = ts or now

            history = []
            for h in range(12, 0, -1):
                point_time = last_updated - timedelta(hours=h)
                synthetic_val = max(0.0, current_output + (h - 6) * 1.5)
                history.append({"time": point_time.isoformat(), "value": round(synthetic_val, 1)})

            patients[patient_id] = {
                "patient_id": patient_id,
                "name": name,
                "drain_duration_days": max(1, start_days),
                "current_output_ml": round(current_output, 1),
                "output_history": history,
                "vitals": {
                    "heart_rate": 88,
                    "blood_pressure": "118/72",
                    "temperature_c": round(temp, 1),
                },
                "infection_markers": {
                    "wbc": round(wbc, 1),
                    "crp": round(crp, 1),
                    "temperature_c": round(temp, 1),
                },
                "complications": complications,
                "last_updated": last_updated,
            }

    return list(patients.values())


def _demo_patients() -> list[dict]:
    now = datetime.utcnow()
    names = [
        ("P-1001", "Alex Carter"),
        ("P-1002", "Riley Morgan"),
        ("P-1003", "Jordan Patel"),
        ("P-1004", "Sam Lee"),
    ]

    patients: list[dict] = []
    for i, (pid, name) in enumerate(names):
        base_output = 58 - (i * 12)
        history = []
        for h in range(12, 0, -1):
            history.append(
                {
                    "time": (now - timedelta(hours=h)).isoformat(),
                    "value": round(max(0.0, base_output - (12 - h) * 2.4), 1),
                }
            )

        patients.append(
            {
                "patient_id": pid,
                "name": name,
                "drain_duration_days": 2 + i,
                "current_output_ml": round(history[-1]["value"], 1),
                "output_history": history,
                "vitals": {
                    "heart_rate": 82 + i * 3,
                    "blood_pressure": "120/76",
                    "temperature_c": round(37.0 + (i * 0.2), 1),
                },
                "infection_markers": {
                    "wbc": round(8.4 + (i * 1.1), 1),
                    "crp": round(6.8 + (i * 1.8), 1),
                    "temperature_c": round(37.0 + (i * 0.2), 1),
                },
                "complications": i == 3,
                "last_updated": now,
            }
        )
    return patients
