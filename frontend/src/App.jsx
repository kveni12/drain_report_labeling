import { useEffect, useMemo, useState } from 'react'
import PatientList from './components/PatientList'
import PatientDashboard from './components/PatientDashboard'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'
const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws/patient-updates'

function sortByName(items) {
  return [...items].sort((a, b) => a.name.localeCompare(b.name))
}

export default function App() {
  const [patientsMap, setPatientsMap] = useState({})
  const [recommendations, setRecommendations] = useState({})
  const [selectedPatientId, setSelectedPatientId] = useState(null)
  const [wsState, setWsState] = useState('connecting')

  useEffect(() => {
    fetch(`${API_BASE}/patients`)
      .then((res) => res.json())
      .then((rows) => {
        const next = {}
        rows.forEach((row) => {
          next[row.patient_id] = row
        })
        setPatientsMap(next)
        if (!selectedPatientId && rows[0]) {
          setSelectedPatientId(rows[0].patient_id)
        }
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    const ws = new WebSocket(WS_URL)

    ws.onopen = () => setWsState('connected')
    ws.onclose = () => setWsState('disconnected')
    ws.onerror = () => setWsState('error')

    ws.onmessage = (event) => {
      const payload = JSON.parse(event.data)
      if (payload.event !== 'patient_update') return

      const patient = payload.patient
      const recommendation = payload.recommendation

      setPatientsMap((prev) => ({ ...prev, [patient.patient_id]: patient }))
      setRecommendations((prev) => ({ ...prev, [patient.patient_id]: recommendation }))

      setSelectedPatientId((prevSelected) => prevSelected || patient.patient_id)
    }

    const keepAlive = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send('ping')
      }
    }, 10000)

    return () => {
      clearInterval(keepAlive)
      ws.close()
    }
  }, [])

  const patients = useMemo(() => sortByName(Object.values(patientsMap)), [patientsMap])
  const selectedPatient = selectedPatientId ? patientsMap[selectedPatientId] : null
  const selectedRecommendation = selectedPatientId ? recommendations[selectedPatientId] : null

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto flex max-w-7xl items-center justify-between">
          <h1 className="text-lg font-bold text-slate-900">Interventional Radiology Drain Management</h1>
          <p className="text-sm text-slate-500">WebSocket: {wsState}</p>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 flex-col lg:flex-row">
        <PatientList
          patients={patients}
          selectedPatientId={selectedPatientId}
          onSelect={setSelectedPatientId}
        />
        <PatientDashboard patient={selectedPatient} recommendation={selectedRecommendation} />
      </div>
    </div>
  )
}
