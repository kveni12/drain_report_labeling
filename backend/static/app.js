const state = {
  patients: {},
  recommendations: {},
  modelConsensus: {},
  selectedPatientId: null,
};

function severity(status) {
  if (status === 'red') return 0;
  if (status === 'yellow') return 1;
  return 2;
}

function getStatusClass(status) {
  if (status === 'green') return 'green';
  if (status === 'red') return 'red';
  return 'yellow';
}

function fmtTime(value) {
  if (!value) return 'N/A';
  return new Date(value).toLocaleString();
}

function selectedPatient() {
  return state.selectedPatientId ? state.patients[state.selectedPatientId] : null;
}

function selectedRecommendation() {
  return state.selectedPatientId ? state.recommendations[state.selectedPatientId] : null;
}

function selectedConsensus() {
  return state.selectedPatientId ? state.modelConsensus[state.selectedPatientId] : null;
}

function renderQueueSummary(patients) {
  const counts = { green: 0, yellow: 0, red: 0 };
  patients.forEach((p) => {
    counts[getStatusClass(p.status)] += 1;
  });

  document.getElementById('queueCounts').textContent =
    `High risk ${counts.red} | Monitor ${counts.yellow} | Ready ${counts.green}`;
}

function renderPatientList() {
  const list = document.getElementById('patientList');
  const patients = Object.values(state.patients).sort((a, b) => {
    const s = severity(a.status) - severity(b.status);
    if (s !== 0) return s;
    return a.name.localeCompare(b.name);
  });

  renderQueueSummary(patients);
  list.innerHTML = '';

  for (const p of patients) {
    const rec = state.recommendations[p.patient_id];
    const confidencePct = rec ? Math.round((rec.confidence || 0) * 100) : '--';
    const statusClass = getStatusClass(p.status);

    const btn = document.createElement('button');
    btn.className = `patient-btn ${statusClass} ${state.selectedPatientId === p.patient_id ? 'active' : ''}`;
    btn.onclick = () => {
      state.selectedPatientId = p.patient_id;
      renderAll();
    };

    btn.innerHTML = `
      <div class="patient-top">
        <span class="patient-name">${p.name}</span>
        <span class="badge ${statusClass}">${statusClass.toUpperCase()}</span>
      </div>
      <div class="patient-line">
        <span>ID ${p.patient_id}</span>
        <span>Output ${Number(p.current_output_ml).toFixed(1)} mL</span>
      </div>
      <div class="patient-line">
        <span>${p.infection_status}</span>
        <span>Conf ${confidencePct}%</span>
      </div>
    `;

    list.appendChild(btn);
  }
}

function renderHeader(patient) {
  const el = document.getElementById('patientHeader');
  if (!patient) {
    el.textContent = 'Select a patient from the queue.';
    return;
  }

  const rec = selectedRecommendation();
  const plan = rec ? rec.label : 'Pending';

  el.innerHTML = `
    <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
      <div>
        <div style="font-size:20px;font-weight:700;">${patient.name}</div>
        <div style="font-size:13px;color:#60758e;">Patient ID: ${patient.patient_id} | Recommendation: ${plan}</div>
      </div>
      <div style="font-size:13px;color:#60758e;">Last updated: ${fmtTime(patient.last_updated)}</div>
    </div>
  `;
}

function renderMetrics(patient) {
  const el = document.getElementById('metrics');
  if (!patient) {
    el.innerHTML = '';
    return;
  }

  const im = patient.infection_markers || {};
  el.innerHTML = `
    <div class="metric"><div class="label">Drain Duration</div><div class="value">${patient.drain_duration_days} d</div></div>
    <div class="metric"><div class="label">Current Output</div><div class="value">${Number(patient.current_output_ml).toFixed(1)} mL</div></div>
    <div class="metric"><div class="label">WBC</div><div class="value">${Number(im.wbc || 0).toFixed(1)}</div></div>
    <div class="metric"><div class="label">Temp / CRP</div><div class="value">${Number(im.temperature_c || 0).toFixed(1)} C / ${Number(im.crp || 0).toFixed(1)}</div></div>
  `;
}

function renderChart(history = []) {
  const svg = document.getElementById('chart');
  const w = 900;
  const h = 260;
  const pad = 22;

  if (!history.length) {
    svg.innerHTML = '';
    return;
  }

  const values = history.map((p) => Number(p.value));
  const minV = Math.min(...values);
  const maxV = Math.max(...values);
  const span = Math.max(1, maxV - minV);

  const points = history
    .map((p, i) => {
      const x = pad + (i * (w - 2 * pad)) / Math.max(1, history.length - 1);
      const y = h - pad - ((Number(p.value) - minV) * (h - 2 * pad)) / span;
      return `${x},${y}`;
    })
    .join(' ');

  svg.innerHTML = `<polyline class="line" points="${points}"></polyline>`;
}

function renderRecommendation(patient, recommendation) {
  const el = document.getElementById('recommendation');
  if (!patient || !recommendation) {
    el.innerHTML = 'Waiting for recommendation stream...';
    el.className = 'panel recommendation';
    return;
  }

  const tone = recommendation.label === 'Ready for removal'
    ? 'green'
    : recommendation.label === 'High risk'
      ? 'red'
      : 'yellow';

  el.className = `panel recommendation ${tone}`;
  const items = (recommendation.rationale || []).map((r) => `<li>${r}</li>`).join('');
  const consensus = selectedConsensus();
  const consensusText = consensus
    ? `${consensus.consensus} | remove_yes ${consensus.remove_yes}/${consensus.n_models} | exchange_yes ${consensus.exchange_yes}/${consensus.n_models}`
    : 'Model consensus pending';

  el.innerHTML = `
    <div style="font-size:20px;font-weight:800;">${recommendation.label}</div>
    <div style="margin-top:4px;font-weight:700;">Confidence ${Math.round((recommendation.confidence || 0) * 100)}%</div>
    <div style="margin-top:6px;color:#334155;font-size:13px;">${consensusText}</div>
    <ul>${items}</ul>
  `;
}

async function refreshEhrState() {
  try {
    const res = await fetch('/ehr/source-status');
    const data = await res.json();
    const pullTime = data.last_pull_at ? new Date(data.last_pull_at).toLocaleTimeString() : 'never';
    const stateLabel = data.is_live_file_present ? 'LIVE FILE' : 'SIMULATED';
    document.getElementById('ehrState').textContent = `EHR Pull: ${stateLabel} | Last ${pullTime}`;
  } catch {
    document.getElementById('ehrState').textContent = 'EHR Pull: unavailable';
  }
}

function renderAll() {
  const patient = selectedPatient();
  const rec = selectedRecommendation();
  renderPatientList();
  renderHeader(patient);
  renderMetrics(patient);
  renderChart(patient?.output_history || []);
  renderRecommendation(patient, rec);
}

async function hydrate() {
  try {
    const res = await fetch('/patients');
    const rows = await res.json();
    for (const row of rows) {
      state.patients[row.patient_id] = row;
      if (!state.selectedPatientId) state.selectedPatientId = row.patient_id;
    }
    renderAll();
  } catch (e) {
    console.error(e);
  }
}

function connectWs() {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${protocol}//${location.host}/ws/patient-updates`);
  const wsState = document.getElementById('wsState');

  ws.onopen = () => (wsState.textContent = 'Stream: connected');
  ws.onerror = () => (wsState.textContent = 'Stream: error');
  ws.onclose = () => {
    wsState.textContent = 'Stream: reconnecting';
    setTimeout(connectWs, 1500);
  };

  ws.onmessage = (event) => {
    const payload = JSON.parse(event.data);
    if (payload.event !== 'patient_update') return;

    const p = payload.patient;
    state.patients[p.patient_id] = p;
    state.recommendations[p.patient_id] = payload.recommendation;
    if (payload.model_consensus) {
      state.modelConsensus[p.patient_id] = payload.model_consensus;
    }
    if (!state.selectedPatientId) state.selectedPatientId = p.patient_id;

    renderAll();
  };

  setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) ws.send('ping');
  }, 10000);
}

hydrate();
refreshEhrState();
connectWs();
setInterval(refreshEhrState, 4000);
