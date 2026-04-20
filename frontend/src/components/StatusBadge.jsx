const statusClasses = {
  green: 'bg-emerald-100 text-emerald-700 border-emerald-300',
  yellow: 'bg-amber-100 text-amber-700 border-amber-300',
  red: 'bg-rose-100 text-rose-700 border-rose-300'
}

export default function StatusBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-1 text-xs font-semibold ${statusClasses[status] || statusClasses.yellow}`}
    >
      {status?.toUpperCase() || 'UNKNOWN'}
    </span>
  )
}
