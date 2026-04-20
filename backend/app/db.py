from __future__ import annotations

import glob
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


def _now_iso() -> str:
    return datetime.utcnow().isoformat()


def _db_path(data_dir: str) -> str:
    return str(Path(data_dir) / "drain_dashboard.db")


def connect_db(data_dir: str) -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(data_dir), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS patients (
            patient_id TEXT PRIMARY KEY,
            name TEXT,
            mrn TEXT,
            source TEXT,
            last_updated TEXT
        );

        CREATE TABLE IF NOT EXISTS patient_metrics (
            patient_id TEXT PRIMARY KEY,
            drain_duration_days INTEGER,
            current_output_ml REAL,
            wbc REAL,
            crp REAL,
            temp_c REAL,
            complications INTEGER,
            infection_status TEXT,
            updated_at TEXT,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id)
        );

        CREATE TABLE IF NOT EXISTS output_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id TEXT,
            timestamp TEXT,
            value REAL,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id)
        );

        CREATE TABLE IF NOT EXISTS model_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id TEXT,
            model_family TEXT,
            model_name TEXT,
            should_remove TEXT,
            should_exchange TEXT,
            rationale TEXT,
            confidence REAL,
            note_id TEXT,
            note_csn_id TEXT,
            source_file TEXT,
            created_at TEXT,
            UNIQUE(model_name, note_id, note_csn_id)
        );
        """
    )
    conn.commit()


def _infection_status(wbc: float, crp: float, temp_c: float) -> str:
    if wbc >= 11 or crp >= 10 or temp_c >= 38:
        return "Elevated"
    return "Controlled"


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default


def _safe_int(v: Any, default: int = 0) -> int:
    try:
        if pd.isna(v):
            return default
        return int(float(v))
    except Exception:
        return default


def _safe_str(v: Any, default: str = "") -> str:
    if v is None:
        return default
    s = str(v).strip()
    return default if s.lower() == "nan" else s


def upsert_patient_state(conn: sqlite3.Connection, patient: dict, source: str = "runtime") -> None:
    patient_id = str(patient["patient_id"])
    name = str(patient.get("name", f"Patient {patient_id}"))
    mrn = str(patient.get("mrn", ""))
    last_updated = patient.get("last_updated")
    if hasattr(last_updated, "isoformat"):
        last_updated = last_updated.isoformat()
    last_updated = _safe_str(last_updated, _now_iso())

    wbc = _safe_float(patient.get("infection_markers", {}).get("wbc"), 0.0)
    crp = _safe_float(patient.get("infection_markers", {}).get("crp"), 0.0)
    temp_c = _safe_float(patient.get("infection_markers", {}).get("temperature_c"), 37.0)
    infection_status = _infection_status(wbc, crp, temp_c)

    conn.execute(
        """
        INSERT INTO patients(patient_id, name, mrn, source, last_updated)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(patient_id) DO UPDATE SET
          name=excluded.name,
          mrn=excluded.mrn,
          source=excluded.source,
          last_updated=excluded.last_updated
        """,
        (patient_id, name, mrn, source, last_updated),
    )

    conn.execute(
        """
        INSERT INTO patient_metrics(
          patient_id, drain_duration_days, current_output_ml, wbc, crp, temp_c,
          complications, infection_status, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(patient_id) DO UPDATE SET
          drain_duration_days=excluded.drain_duration_days,
          current_output_ml=excluded.current_output_ml,
          wbc=excluded.wbc,
          crp=excluded.crp,
          temp_c=excluded.temp_c,
          complications=excluded.complications,
          infection_status=excluded.infection_status,
          updated_at=excluded.updated_at
        """,
        (
            patient_id,
            _safe_int(patient.get("drain_duration_days"), 1),
            _safe_float(patient.get("current_output_ml"), 0.0),
            wbc,
            crp,
            temp_c,
            1 if patient.get("complications") else 0,
            infection_status,
            _now_iso(),
        ),
    )

    for point in patient.get("output_history", [])[-12:]:
        ts = _safe_str(point.get("time"), _now_iso())
        val = _safe_float(point.get("value"), 0.0)
        conn.execute(
            "INSERT INTO output_history(patient_id, timestamp, value) VALUES (?, ?, ?)",
            (patient_id, ts, val),
        )

    conn.execute(
        """
        DELETE FROM output_history
        WHERE id IN (
          SELECT id FROM output_history
          WHERE patient_id = ?
          ORDER BY id DESC
          LIMIT -1 OFFSET 80
        )
        """,
        (patient_id,),
    )

    conn.commit()


def seed_patients_from_memory(conn: sqlite3.Connection, patients: list[dict], source: str = "startup") -> None:
    for patient in patients:
        upsert_patient_state(conn, patient, source=source)


def _confidence_from_text(value: str) -> float:
    v = _safe_str(value, "").lower()
    if v in {"yes", "no"}:
        return 0.82
    if v in {"possible"}:
        return 0.58
    if v in {"uncertain"}:
        return 0.50
    return 0.45


def _model_name_from_file(path: str) -> tuple[str, str]:
    p = path.lower()
    if "llama" in p:
        return "agentic", "llama"
    if "mistral" in p:
        return "agentic", "mistral"
    if "qwen" in p:
        return "agentic", "qwen"
    return "agentic", Path(path).stem


def _build_note_to_patient_map(data_dir: str) -> dict[tuple[str, str], dict[str, str]]:
    result: dict[tuple[str, str], dict[str, str]] = {}
    merged = Path(data_dir).parent / "merged_drain_data_combined_notes.csv"
    if not merged.exists():
        return result

    try:
        df = pd.read_csv(merged, usecols=["NoteID", "NoteCSNID", "PatientID", "MRN_x", "PatientNM_x"])
    except Exception:
        return result

    for _, row in df.iterrows():
        note_id = _safe_str(row.get("NoteID"))
        note_csn = _safe_str(row.get("NoteCSNID"))
        pid = _safe_str(row.get("PatientID")) or _safe_str(row.get("MRN_x"))
        name = _safe_str(row.get("PatientNM_x"), f"Patient {pid}" if pid else "Unknown Patient")
        if not pid:
            continue
        result[(note_id, note_csn)] = {"patient_id": pid, "name": name, "mrn": pid}
    return result


def ingest_model_outputs(conn: sqlite3.Connection, repo_root: str, data_dir: str) -> int:
    patterns = [
        "agentic_*/*_results.csv",
        "agentic_*/*_init_results.csv",
        "ablation_*/*_results.csv",
    ]
    files: list[str] = []
    for pattern in patterns:
        files.extend(glob.glob(str(Path(repo_root) / pattern)))

    note_map = _build_note_to_patient_map(data_dir)
    inserted = 0

    for csv_path in sorted(set(files)):
        try:
            df = pd.read_csv(csv_path)
        except Exception:
            continue

        family, model_name = _model_name_from_file(csv_path)

        remove_col = "Should Remove Drain" if "Should Remove Drain" in df.columns else None
        exchange_col = "Should Exchange Drain" if "Should Exchange Drain" in df.columns else None
        rationale_col = "Rationale" if "Rationale" in df.columns else None

        for _, row in df.iterrows():
            note_id = _safe_str(row.get("NoteID"))
            note_csn_id = _safe_str(row.get("NoteCSNID"))
            mapping = note_map.get((note_id, note_csn_id)) or note_map.get((note_id, "")) or note_map.get(("", note_csn_id))

            if mapping:
                patient_id = mapping["patient_id"]
                conn.execute(
                    """
                    INSERT INTO patients(patient_id, name, mrn, source, last_updated)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(patient_id) DO NOTHING
                    """,
                    (patient_id, mapping.get("name", patient_id), mapping.get("mrn", patient_id), "model_map", _now_iso()),
                )
            else:
                fallback = note_id or note_csn_id
                if not fallback:
                    continue
                patient_id = f"NOTE-{fallback}"
                conn.execute(
                    """
                    INSERT INTO patients(patient_id, name, mrn, source, last_updated)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(patient_id) DO NOTHING
                    """,
                    (patient_id, f"Mapped {patient_id}", patient_id, "model_fallback", _now_iso()),
                )

            should_remove = _safe_str(row.get(remove_col)) if remove_col else ""
            should_exchange = _safe_str(row.get(exchange_col)) if exchange_col else ""
            rationale = _safe_str(row.get(rationale_col)) if rationale_col else ""
            confidence = max(_confidence_from_text(should_remove), _confidence_from_text(should_exchange))

            conn.execute(
                """
                INSERT INTO model_predictions(
                    patient_id, model_family, model_name, should_remove, should_exchange,
                    rationale, confidence, note_id, note_csn_id, source_file, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(model_name, note_id, note_csn_id) DO UPDATE SET
                    patient_id=excluded.patient_id,
                    should_remove=excluded.should_remove,
                    should_exchange=excluded.should_exchange,
                    rationale=excluded.rationale,
                    confidence=excluded.confidence,
                    source_file=excluded.source_file,
                    created_at=excluded.created_at
                """,
                (
                    patient_id,
                    family,
                    model_name,
                    should_remove,
                    should_exchange,
                    rationale,
                    confidence,
                    note_id,
                    note_csn_id,
                    os.path.relpath(csv_path, repo_root),
                    _now_iso(),
                ),
            )
            inserted += 1

    conn.commit()
    return inserted


def get_model_predictions(conn: sqlite3.Connection, patient_id: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT model_family, model_name, should_remove, should_exchange, rationale,
               confidence, note_id, note_csn_id, source_file, created_at
        FROM model_predictions
        WHERE patient_id = ?
        ORDER BY model_name, created_at DESC
        """,
        (patient_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_model_consensus(conn: sqlite3.Connection, patient_id: str) -> dict:
    rows = get_model_predictions(conn, patient_id)
    if not rows:
        return {
            "patient_id": patient_id,
            "n_models": 0,
            "remove_yes": 0,
            "exchange_yes": 0,
            "consensus": "No model predictions",
            "mean_confidence": 0.0,
        }

    remove_yes = sum(1 for r in rows if _safe_str(r.get("should_remove")).lower() == "yes")
    exchange_yes = sum(1 for r in rows if _safe_str(r.get("should_exchange")).lower() == "yes")
    n = len(rows)
    mean_conf = round(sum(float(r.get("confidence") or 0.0) for r in rows) / n, 3)

    if remove_yes >= max(2, n // 2 + 1):
        consensus = "Model consensus: remove"
    elif exchange_yes >= max(2, n // 2 + 1):
        consensus = "Model consensus: exchange"
    else:
        consensus = "Model consensus: monitor"

    return {
        "patient_id": patient_id,
        "n_models": n,
        "remove_yes": remove_yes,
        "exchange_yes": exchange_yes,
        "consensus": consensus,
        "mean_confidence": mean_conf,
    }
