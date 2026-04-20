export default function MetricsCards({ patient }) {
  if (!patient) {
    return <div className="rounded-lg border border-slate-200 bg-white p-4">Select a patient.</div>
  }

  const cards = [
    { label: 'Drain Duration', value: `${patient.drain_duration_days} days` },
    { label: 'Current Output', value: `${patient.current_output_ml.toFixed(1)} mL` },
    { label: 'Infection Status', value: patient.infection_status }
  ]

  return (
    <div className="grid gap-3 md:grid-cols-3">
      {cards.map((card) => (
        <div key={card.label} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs uppercase tracking-wide text-slate-500">{card.label}</p>
          <p className="mt-1 text-2xl font-semibold text-slate-900">{card.value}</p>
        </div>
      ))}
    </div>
  )
}
