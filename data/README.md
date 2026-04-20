Place clinical Excel files here for startup loading.

Optional live EHR pull file:
- `ehr_feed.csv`

`ehr_feed.csv` columns:
- `patient_id`
- `timestamp`
- `output_ml`
- `wbc`
- `crp`
- `temp_c`
- `duration_days`
- `complications`

The backend polls `ehr_feed.csv` every ~3 seconds and pushes updates to the dashboard via WebSocket.

A template sample is provided as `ehr_feed.sample.csv`.
