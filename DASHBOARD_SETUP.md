# IR Drain Dashboard Prototype (EHR Triage Style)

## Run (no Node.js)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATA_DIR=../data
uvicorn app.main:app --host 0.0.0.0 --port 8010
```

Open:

- Dashboard: `http://<cluster-host>:8010/`
- API docs: `http://<cluster-host>:8010/docs`

## Live update behavior

- WebSocket stream updates continuously at `/ws/patient-updates`
- Queue and recommendation panel update in real time
- UI is now EHR triage style (acuity queue + clinical metrics + recommendation)

## EHR pull feed (AiDoc-like workflow simulation)

The backend now pulls updates from:

- `data/ehr_feed.csv`

Polling interval: every ~3 seconds.

Expected columns:

- `patient_id`
- `timestamp`
- `output_ml`
- `wbc`
- `crp`
- `temp_c`
- `duration_days`
- `complications`

A sample file is included:

- `data/ehr_feed.sample.csv`

To activate sample feed:

```bash
cp ../data/ehr_feed.sample.csv ../data/ehr_feed.csv
```

Then edit `../data/ehr_feed.csv` while app is running to see near-real-time ingest + push.

## EHR status endpoint

- `GET /ehr/source-status`

Returns last pull time, rows processed, and whether live feed file exists.

## Fillable database + agentic model ingest

At startup, the backend creates and fills:

- `data/drain_dashboard.db`

It ingests:

- Patient runtime state from your clinical data files
- Agentic/ablation outputs from folders like `agentic_*` and `ablation_*`

Useful endpoints:

- `GET /patients/{patient_id}/models` (per-model votes + consensus)
- `POST /db/patients/upsert` (manual patient update)
- `POST /db/models/upsert` (manual model prediction upsert)

Example patient upsert:

```bash
curl -X POST http://localhost:8010/db/patients/upsert \
  -H 'Content-Type: application/json' \
  -d '{"patient_id":"P-1001","name":"Alex Carter","drain_duration_days":7,"current_output_ml":14.2,"infection_markers":{"wbc":8.4,"crp":4.2,"temperature_c":36.9},"complications":false}'
```

Example model upsert:

```bash
curl -X POST http://localhost:8010/db/models/upsert \
  -H 'Content-Type: application/json' \
  -d '{"patient_id":"P-1001","model_name":"llama","model_family":"agentic","should_remove":"Yes","should_exchange":"No","confidence":0.84,"rationale":"Low output and controlled infection","note_id":"manual-1","note_csn_id":"manual-1"}'
```

## Important note

This is a prototype integration pattern, not a direct hospital EHR connector. In production, this pull worker is where you'd plug HL7/FHIR/ADT interfaces.
