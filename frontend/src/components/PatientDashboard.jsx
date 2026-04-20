import MetricsCards from './MetricsCards'
import OutputChart from './OutputChart'
import RecommendationPanel from './RecommendationPanel'

function formatTimestamp(value) {
  if (!value) return 'N/A'
  const d = new Date(value)
  return d.toLocaleString()
}

export default function PatientDashboard({ patient, recommendation }) {
  if (!patient) {
    return (
      <main className="flex flex-1 items-center justify-center p-8">
        <div className="rounded-lg border border-slate-300 bg-white p-8 text-slate-600 shadow-sm">
          Select a patient from the sidebar.
        </div>
      </main>
    )
  }

  return (
    <main className="flex-1 space-y-4 p-5 lg:p-6">
      <header className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-bold text-slate-900">{patient.name}</h1>
            <p className="text-sm text-slate-500">Patient ID: {patient.patient_id}</p>
          </div>
          <p className="text-sm text-slate-500">Last updated: {formatTimestamp(patient.last_updated)}</p>
        </div>
      </header>

      <MetricsCards patient={patient} />
      <OutputChart history={patient.output_history} />
      <RecommendationPanel recommendation={recommendation} />
    </main>
  )
}
