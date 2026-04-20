from __future__ import annotations

import asyncio
import os
import sqlite3
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .data_loader import load_patient_data
from .db import (
    connect_db,
    get_model_consensus,
    get_model_predictions,
    ingest_model_outputs,
    init_db,
    seed_patients_from_memory,
    upsert_patient_state,
)
from .ehr_feed import pull_ehr_feed_loop
from .recommendation import get_recommendation
from .simulator import run_patient_simulator
from .websocket_manager import ConnectionManager

DATA_DIR = os.getenv("DATA_DIR", "/data")
REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

app = FastAPI(title="IR Drain Management Dashboard API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = ConnectionManager()
patients: list[dict] = []
patient_lookup: dict[str, dict] = {}
simulation_tasks: list[asyncio.Task] = []
ehr_state: dict = {"last_pull_at": None, "last_file_mtime": None, "processed_rows": 0, "source": ""}
db_conn: sqlite3.Connection | None = None
db_state: dict = {"models_ingested": 0, "db_path": ""}
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _compute_summary(patient: dict) -> dict:
    rec = get_recommendation(patient)
    trend = _output_trend(patient)
    infection_status = (
        "Elevated"
        if (
            patient["infection_markers"]["wbc"] >= 11
            or patient["infection_markers"]["temperature_c"] >= 38
            or patient["infection_markers"]["crp"] >= 10
        )
        else "Controlled"
    )
    status = "green" if rec.label == "Ready for removal" else "red" if rec.label == "High risk" else "yellow"

    return {
        "patient_id": patient["patient_id"],
        "name": patient["name"],
        "drain_duration_days": patient["drain_duration_days"],
        "current_output_ml": patient["current_output_ml"],
        "output_trend": trend,
        "infection_status": infection_status,
        "complications": patient["complications"],
        "status": status,
        "last_updated": patient["last_updated"],
    }


def _output_trend(patient: dict) -> str:
    points = patient["output_history"][-3:]
    if len(points) < 2:
        return "stable"
    delta = points[-1]["value"] - points[0]["value"]
    if delta < -3:
        return "down"
    if delta > 3:
        return "up"
    return "stable"


def _build_patient_payload(patient: dict) -> dict:
    return {
        **_compute_summary(patient),
        "output_history": patient["output_history"],
        "vitals": patient["vitals"],
        "infection_markers": patient["infection_markers"],
    }


async def _broadcast_patient_update(patient_id: str) -> None:
    patient = patient_lookup.get(patient_id)
    if not patient:
        return
    if db_conn:
        upsert_patient_state(db_conn, patient, source="stream")

    await manager.broadcast_json(
        {
            "event": "patient_update",
            "patient": _build_patient_payload(patient),
            "recommendation": get_recommendation(patient).model_dump(),
            "model_consensus": get_model_consensus(db_conn, patient_id) if db_conn else {},
        }
    )


async def _persist_patient_state(patient_id: str) -> None:
    if not db_conn:
        return
    patient = patient_lookup.get(patient_id)
    if not patient:
        return
    upsert_patient_state(db_conn, patient, source="runtime")


@app.on_event("startup")
async def startup() -> None:
    global patients, patient_lookup, simulation_tasks, db_conn

    patients = load_patient_data(DATA_DIR)
    patient_lookup = {p["patient_id"]: p for p in patients}
    db_conn = connect_db(DATA_DIR)
    init_db(db_conn)
    seed_patients_from_memory(db_conn, patients, source="startup")
    db_state["models_ingested"] = ingest_model_outputs(db_conn, REPO_ROOT, DATA_DIR)
    db_state["db_path"] = str(Path(DATA_DIR) / "drain_dashboard.db")

    for patient in patients:
        simulation_tasks.append(
            asyncio.create_task(
                run_patient_simulator(patient, manager, on_update=_persist_patient_state)
            )
        )

    simulation_tasks.append(
        asyncio.create_task(
            pull_ehr_feed_loop(
                data_dir=DATA_DIR,
                patient_lookup=patient_lookup,
                broadcast_update=_broadcast_patient_update,
                state=ehr_state,
                poll_seconds=3.0,
            )
        )
    )


@app.on_event("shutdown")
async def shutdown() -> None:
    for task in simulation_tasks:
        task.cancel()
    if db_conn:
        db_conn.close()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "timestamp": datetime.utcnow().isoformat()}


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/patients")
def get_patients() -> list[dict]:
    return [_compute_summary(p) for p in patients]


@app.get("/ehr/source-status")
def get_ehr_source_status() -> dict:
    return {
        "last_pull_at": ehr_state.get("last_pull_at"),
        "processed_rows": ehr_state.get("processed_rows", 0),
        "source": ehr_state.get("source", ""),
        "is_live_file_present": Path(DATA_DIR, "ehr_feed.csv").exists(),
        "models_ingested": db_state.get("models_ingested", 0),
        "db_path": db_state.get("db_path", ""),
    }


@app.get("/patients/{patient_id}")
def get_patient(patient_id: str) -> dict:
    patient = patient_lookup.get(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    return _build_patient_payload(patient)


@app.get("/patients/{patient_id}/summary")
def get_patient_summary(patient_id: str) -> dict:
    patient = patient_lookup.get(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return _compute_summary(patient)


@app.get("/patients/{patient_id}/recommendation")
def get_patient_recommendation(patient_id: str) -> dict:
    patient = patient_lookup.get(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return get_recommendation(patient).model_dump()


@app.get("/patients/{patient_id}/models")
def get_patient_models(patient_id: str) -> dict:
    if not db_conn:
        raise HTTPException(status_code=500, detail="Database not initialized")
    if patient_id not in patient_lookup:
        raise HTTPException(status_code=404, detail="Patient not found")
    return {
        "patient_id": patient_id,
        "predictions": get_model_predictions(db_conn, patient_id),
        "consensus": get_model_consensus(db_conn, patient_id),
    }


@app.post("/db/patients/upsert")
def upsert_patient(payload: dict) -> dict:
    if not db_conn:
        raise HTTPException(status_code=500, detail="Database not initialized")
    patient_id = str(payload.get("patient_id", "")).strip()
    if not patient_id:
        raise HTTPException(status_code=400, detail="patient_id is required")

    existing = patient_lookup.get(patient_id, {})
    merged = {
        **existing,
        **payload,
        "patient_id": patient_id,
        "infection_markers": {**existing.get("infection_markers", {}), **payload.get("infection_markers", {})},
        "vitals": {**existing.get("vitals", {}), **payload.get("vitals", {})},
    }
    if "output_history" not in merged:
        merged["output_history"] = existing.get("output_history", [])
    if "last_updated" not in merged:
        merged["last_updated"] = datetime.utcnow()

    patient_lookup[patient_id] = merged
    if not any(p["patient_id"] == patient_id for p in patients):
        patients.append(merged)

    upsert_patient_state(db_conn, merged, source="manual_upsert")
    return {"ok": True, "patient_id": patient_id}


@app.post("/db/models/upsert")
def upsert_model_prediction(payload: dict) -> dict:
    if not db_conn:
        raise HTTPException(status_code=500, detail="Database not initialized")
    patient_id = str(payload.get("patient_id", "")).strip()
    model_name = str(payload.get("model_name", "")).strip()
    if not patient_id or not model_name:
        raise HTTPException(status_code=400, detail="patient_id and model_name are required")

    db_conn.execute(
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
            str(payload.get("model_family", "manual")),
            model_name,
            str(payload.get("should_remove", "")),
            str(payload.get("should_exchange", "")),
            str(payload.get("rationale", "")),
            float(payload.get("confidence", 0.5)),
            str(payload.get("note_id", "")),
            str(payload.get("note_csn_id", "")),
            str(payload.get("source_file", "manual_api")),
            datetime.utcnow().isoformat(),
        ),
    )
    db_conn.commit()
    return {"ok": True, "patient_id": patient_id, "model_name": model_name}


@app.websocket("/ws/patient-updates")
async def ws_patient_updates(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    try:
        for p in patients:
            await websocket.send_json(
                {
                    "event": "patient_update",
                    "patient": _build_patient_payload(p),
                    "recommendation": get_recommendation(p).model_dump(),
                    "model_consensus": get_model_consensus(db_conn, p["patient_id"]) if db_conn else {},
                }
            )

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
