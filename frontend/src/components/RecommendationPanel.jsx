const styleByLabel = {
  'Ready for removal': 'border-emerald-300 bg-emerald-50 text-emerald-800',
  Monitor: 'border-amber-300 bg-amber-50 text-amber-800',
  'High risk': 'border-rose-300 bg-rose-50 text-rose-800'
}

export default function RecommendationPanel({ recommendation }) {
  if (!recommendation) return null

  return (
    <section className={`rounded-lg border p-4 shadow-sm ${styleByLabel[recommendation.label] || styleByLabel.Monitor}`}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-lg font-bold">Recommendation: {recommendation.label}</h3>
        <span className="rounded-full bg-white/80 px-3 py-1 text-sm font-semibold">
          Confidence {(recommendation.confidence * 100).toFixed(0)}%
        </span>
      </div>
      <ul className="mt-3 list-disc pl-5 text-sm">
        {recommendation.rationale?.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </section>
  )
}
