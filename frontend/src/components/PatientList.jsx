import StatusBadge from './StatusBadge'

export default function PatientList({ patients, selectedPatientId, onSelect }) {
  return (
    <aside className="w-full max-w-xs border-r border-slate-200 bg-white/80 p-4 backdrop-blur-sm">
      <h2 className="mb-3 text-lg font-semibold text-slate-900">Patients</h2>
      <div className="space-y-2 overflow-y-auto">
        {patients.map((patient) => (
          <button
            key={patient.patient_id}
            onClick={() => onSelect(patient.patient_id)}
            className={`w-full rounded-lg border p-3 text-left transition ${
              selectedPatientId === patient.patient_id
                ? 'border-clinical-accent bg-teal-50'
                : 'border-slate-200 bg-white hover:border-slate-300'
            }`}
          >
            <div className="mb-1 flex items-center justify-between gap-2">
              <p className="truncate text-sm font-semibold text-slate-900">{patient.name}</p>
              <StatusBadge status={patient.status} />
            </div>
            <p className="text-xs text-slate-500">ID: {patient.patient_id}</p>
          </button>
        ))}
      </div>
    </aside>
  )
}
