import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { getErrorMessage } from '../api/client.js'
import { formatClassName, formatConfidence, formatTimestamp } from '../utils/predictions.js'

export default function HistoryPage() {
  const [predictions, setPredictions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api
      .get('/predictions')
      .then(({ data }) => {
        if (active) setPredictions(Array.isArray(data) ? data : [])
      })
      .catch((err) => {
        if (active) setError(getErrorMessage(err, 'Could not load prediction history.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [])

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-leaf-600">
            PlantGuard AI
          </p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-leaf-900">
            Prediction History
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Review your past leaf scans and detection results.
          </p>
        </div>
        <Link to="/dashboard" className="btn-secondary">
          Back to dashboard
        </Link>
      </div>

      <section className="mt-6 rounded-2xl border border-leaf-100 bg-white p-6 shadow-sm">
        {loading ? (
          <div className="flex items-center justify-center gap-3 py-14 text-sm font-medium text-leaf-700">
            <span className="h-5 w-5 animate-spin rounded-full border-2 border-leaf-200 border-t-leaf-600" />
            Loading history...
          </div>
        ) : error ? (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        ) : predictions.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-leaf-200 bg-leaf-50/40 px-6 py-14 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-leaf-100 text-leaf-700">
              <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" aria-hidden="true">
                <path
                  d="M12 8v4l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
            <h2 className="mt-4 text-lg font-semibold text-leaf-900">No predictions yet</h2>
            <p className="mt-1 max-w-sm text-sm text-slate-500">
              Once you upload a leaf image and run a detection, your results will appear here.
            </p>
            <Link to="/dashboard" className="btn-primary mt-5">
              Go to dashboard
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-leaf-100 text-xs font-semibold uppercase tracking-wider text-leaf-700">
                  <th className="py-3 pr-4">Image filename</th>
                  <th className="py-3 pr-4">Predicted class</th>
                  <th className="py-3 pr-4">Confidence</th>
                  <th className="py-3">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-leaf-100">
                {predictions.map((item) => (
                  <tr key={item.id} className="transition-colors hover:bg-leaf-50/60">
                    <td
                      className="max-w-[220px] truncate py-4 pr-4 font-medium text-leaf-900"
                      title={item.image_filename || ''}
                    >
                      {item.image_filename || '—'}
                    </td>
                    <td className="py-4 pr-4 font-semibold text-leaf-900">
                      {formatClassName(item.predicted_class)}
                    </td>
                    <td className="py-4 pr-4">
                      <span className="rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-leaf-800">
                        {formatConfidence(item.confidence)}
                      </span>
                    </td>
                    <td className="whitespace-nowrap py-4 text-xs text-slate-500">
                      {formatTimestamp(item.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
