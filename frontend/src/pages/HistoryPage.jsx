import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { getErrorMessage } from '../api/client.js'
import { formatClassName, formatConfidence, formatTimestamp } from '../utils/predictions.js'

function triggerBlobDownload(blob, filename) {
  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

export default function HistoryPage() {
  const [predictions, setPredictions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [downloadingId, setDownloadingId] = useState(null)
  const [downloadError, setDownloadError] = useState('')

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

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return predictions
    return predictions.filter((item) => {
      const disease = formatClassName(item.predicted_class || '').toLowerCase()
      const rawDisease = String(item.predicted_class || '').toLowerCase()
      const filename = String(item.image_filename || '').toLowerCase()
      return disease.includes(q) || rawDisease.includes(q) || filename.includes(q)
    })
  }, [predictions, query])

  const handleDownload = async (record) => {
    if (!record?.id || downloadingId) return
    setDownloadError('')
    setDownloadingId(record.id)
    try {
      const response = await api.get(`/predictions/${record.id}/report`, {
        responseType: 'blob',
      })
      const contentDisposition = response.headers?.['content-disposition'] || ''
      const match = contentDisposition.match(/filename="?([^";]+)"?/i)
      const filename = match?.[1] || `plantguard_report_${record.id}.pdf`
      triggerBlobDownload(response.data, filename)
    } catch (err) {
      const blobDetail = err?.response?.data
      if (blobDetail instanceof Blob && blobDetail.type.includes('application/json')) {
        try {
          const text = await blobDetail.text()
          const parsed = JSON.parse(text)
          setDownloadError(parsed?.detail || 'Could not download the PDF report.')
          return
        } catch {
          // fall through
        }
      }
      setDownloadError(getErrorMessage(err, 'Could not download the PDF report.'))
    } finally {
      setDownloadingId(null)
    }
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-leaf-600 dark:text-leaf-400">
            PlantGuard AI
          </p>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-leaf-900 dark:text-leaf-50">
            Prediction History
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Review your past leaf scans, filter results, and download PDF diagnostic reports.
          </p>
        </div>
        <Link to="/dashboard" className="btn-secondary">
          Back to dashboard
        </Link>
      </div>

      <section className="mt-6 rounded-2xl border border-leaf-100 bg-white p-6 shadow-sm dark:border-white/10 dark:bg-[#16241b]">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="w-full max-w-md">
            <label htmlFor="history-search" className="sr-only">
              Filter by disease name or filename
            </label>
            <div className="relative">
              <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-slate-400 dark:text-slate-500">
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">
                  <path d="m21 21-4.3-4.3m1.8-5.2a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                </svg>
              </span>
              <input
                id="history-search"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter by disease or filename..."
                className="w-full rounded-xl border border-leaf-200 bg-white py-2.5 pl-9 pr-3 text-sm text-slate-800 outline-none ring-leaf-300 placeholder:text-slate-400 focus:ring-2 dark:border-white/10 dark:bg-[#121d16] dark:text-slate-100 dark:placeholder:text-slate-500 dark:ring-leaf-700"
              />
            </div>
          </div>
          {!loading && !error && (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Showing <span className="font-semibold text-leaf-700 dark:text-leaf-300">{filtered.length}</span> of{' '}
              <span className="font-semibold text-leaf-700 dark:text-leaf-300">{predictions.length}</span> scans
            </p>
          )}
        </div>

        {downloadError && (
          <div role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
            {downloadError}
          </div>
        )}

        <div className="mt-5">
          {loading ? (
            <div className="flex items-center justify-center gap-3 py-14 text-sm font-medium text-leaf-700 dark:text-leaf-300">
              <span className="h-5 w-5 animate-spin rounded-full border-2 border-leaf-200 border-t-leaf-600 dark:border-white/10 dark:border-t-leaf-400" />
              Loading history...
            </div>
          ) : error ? (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
              {error}
            </div>
          ) : predictions.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-leaf-200 bg-leaf-50/40 px-6 py-14 text-center dark:border-white/10 dark:bg-white/[0.02]">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-leaf-100 text-leaf-700 dark:bg-leaf-900/40 dark:text-leaf-300">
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
              <h2 className="mt-4 text-lg font-semibold text-leaf-900 dark:text-leaf-50">No predictions yet</h2>
              <p className="mt-1 max-w-sm text-sm text-slate-500 dark:text-slate-400">
                Once you upload a leaf image and run a detection, your results will appear here.
              </p>
              <Link to="/dashboard" className="btn-primary mt-5">
                Go to dashboard
              </Link>
            </div>
          ) : filtered.length === 0 ? (
            <div className="rounded-2xl border border-leaf-100 bg-leaf-50/40 px-6 py-10 text-center dark:border-white/10 dark:bg-white/[0.02]">
              <p className="text-sm font-medium text-leaf-900 dark:text-leaf-50">No scans match your filter.</p>
              <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Try a different disease name or filename.</p>
              <button type="button" onClick={() => setQuery('')} className="btn-secondary mt-4">
                Clear filter
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-leaf-100 text-xs font-semibold uppercase tracking-wider text-leaf-700 dark:border-white/10 dark:text-leaf-300">
                    <th className="py-3 pr-4">Image filename</th>
                    <th className="py-3 pr-4">Predicted class</th>
                    <th className="py-3 pr-4">Confidence</th>
                    <th className="py-3 pr-4">Timestamp</th>
                    <th className="py-3">Report</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-leaf-100 dark:divide-white/10">
                  {filtered.map((item) => (
                    <tr key={item.id} className="transition-colors hover:bg-leaf-50/60 dark:hover:bg-white/[0.03]">
                      <td
                        className="max-w-[220px] truncate py-4 pr-4 font-medium text-leaf-900 dark:text-leaf-50"
                        title={item.image_filename || ''}
                      >
                        {item.image_filename || 'Unknown file'}
                      </td>
                      <td className="py-4 pr-4 font-semibold text-leaf-900 dark:text-leaf-50">
                        {formatClassName(item.predicted_class)}
                      </td>
                      <td className="py-4 pr-4">
                        <span className="rounded-full bg-leaf-100 px-3 py-1 text-xs font-semibold text-leaf-800 dark:bg-leaf-900/50 dark:text-leaf-200">
                          {formatConfidence(item.confidence)}
                        </span>
                      </td>
                      <td className="whitespace-nowrap py-4 pr-4 text-xs text-slate-500 dark:text-slate-400">
                        {formatTimestamp(item.created_at)}
                      </td>
                      <td className="py-4">
                        <button
                          type="button"
                          onClick={() => handleDownload(item)}
                          disabled={downloadingId === item.id}
                          className="inline-flex items-center gap-2 rounded-lg border border-leaf-200 bg-white px-3 py-2 text-xs font-semibold text-leaf-800 transition hover:bg-leaf-50 disabled:cursor-not-allowed disabled:opacity-60 dark:border-white/10 dark:bg-white/5 dark:text-leaf-100 dark:hover:bg-white/10"
                        >
                          {downloadingId === item.id ? (
                            <>
                              <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-leaf-200 border-t-leaf-600 dark:border-white/10 dark:border-t-leaf-400" aria-hidden="true" />
                              Preparing...
                            </>
                          ) : (
                            <>
                              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" aria-hidden="true">
                                <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 17v1a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-1" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                              </svg>
                              Download PDF
                            </>
                          )}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
