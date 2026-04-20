import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer
} from 'recharts'

function shortTime(isoValue) {
  if (!isoValue) return '--:--'
  const d = new Date(isoValue)
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export default function OutputChart({ history }) {
  const data = (history || []).map((point) => ({
    ...point,
    label: shortTime(point.time)
  }))

  return (
    <div className="h-80 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-3 text-base font-semibold text-slate-900">Drain Output Trend</h3>
      <ResponsiveContainer width="100%" height="88%">
        <LineChart data={data} margin={{ top: 8, right: 10, left: 0, bottom: 10 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="label" tick={{ fontSize: 12 }} minTickGap={25} />
          <YAxis tick={{ fontSize: 12 }} unit=" mL" />
          <Tooltip />
          <Line
            type="monotone"
            dataKey="value"
            stroke="#0f766e"
            strokeWidth={3}
            dot={false}
            isAnimationActive={true}
            animationDuration={500}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
