import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import api, { getErrorMessage } from '../api/client.js'
import { useAuth } from '../context/AuthContext.jsx'
import { useTheme } from '../context/ThemeContext.jsx'
import {
  formatClassName,
  formatConfidence,
  normalizePredictions,
} from '../utils/predictions.js'

const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const ACCEPT_ATTR = ACCEPTED_TYPES.join(',')

const CHART_COLORS = ['#2d7d45', '#60b679', '#f59e0b']

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-7 w-7 text-leaf-600 dark:text-leaf-400" fill="none" aria-hidden="true">
      <path
        d="M12 16V4m0 0L8 8m4-4 4 4M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function Spinner() {
  return (
    <span
      className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"
      aria-hidden="true"
    />
  )
}

function StatCard({ label, value, hint, tone = 'leaf' }) {
  const toneClasses = {
    leaf: 'bg-leaf-50 text-leaf-700 ring-leaf-100 dark:bg-leaf-900/30 dark:text-leaf-300 dark:ring-white/10',
    amber: 'bg-amber-50 text-amber-700 ring-amber-100 dark:bg-amber-950/30 dark:text-amber-300 dark:ring-amber-900/40',
    slate: 'bg-slate-50 text-slate-700 ring-slate-100 dark:bg-white/5 dark:text-slate-300 dark:ring-white/10',
  }
  return (
    <div className="rounded-2xl border border-leaf-100 bg-white p-5 shadow-sm dark:border-white/10 dark:bg-[#16241b]">
      <p className="text-xs font-semibold uppercase tracking-widest text-slate-500 dark:text-slate-400">{label}</p>
      <p className="mt-2 text-3xl font-bold tracking-tight text-leaf-900 dark:text-leaf-50">{value}</p>
      <p
        className={`mt-3 inline-flex rounded-full px-2.5 py-1 text-[11px] font-medium ring-1 ${toneClasses[tone] || toneClasses.leaf}`}
      >
        {hint}
      </p>
    </div>
  )
}

function isHealthyClass(name) {
  return typeof name === 'string' && name.toLowerCase().includes('healthy')
}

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

function ChartTooltip({ active, payload, isDark }) {
  if (!active || !payload || !payload.length) return null
  const item = payload[0].payload
  return (
    <div className={`rounded-xl border px-3 py-2 text-xs shadow-sm ${isDark ? 'border-white/10 bg-[#16241b] text-slate-100' : 'border-leaf-100 bg-white text-slate-800'}`}>
      <p className="font-semibold">{item.fullName}</p>
      <p className={`mt-0.5 ${isDark ? 'text-leaf-300' : 'text-leaf-700'}`}>Confidence: {item.value.toFixed(1)}%</p>
    </div>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const { isDark } = useTheme()
  const displayName = user?.full_name || user?.email || 'Grower'

  const fileInputRef = useRef(null)
  const previewUrlRef = useRef('')
  const [file, setFile] = useState(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)

  const [history, setHistory] = useState([])
  const [historyLoading, setHistoryLoading] = useState(true)
  const [historyError, setHistoryError] = useState('')
  const [downloadingReport, setDownloadingReport] = useState(false)
  const [reportError, setReportError] = useState('')

  const loadHistory = async () => {
    setHistoryLoading(true)
    setHistoryError('')
    try {
      const { data } = await api.get('/predictions')
      setHistory(Array.isArray(data) ? data : [])
    } catch (err) {
      setHistoryError(getErrorMessage(err, 'Could not load scan summary.'))
    } finally {
      setHistoryLoading(false)
    }
  }

  useEffect(() => {
    loadHistory()
  }, [])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
  }, [])

  const updatePreview = (url) => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
    previewUrlRef.current = url || ''
    setPreviewUrl(url || '')
  }

  const selectFile = (selected) => {
    if (!selected) return
    if (!ACCEPTED_TYPES.includes(selected.type)) {
      setError('Please choose a JPEG, PNG, or WebP image.')
      return
    }
    setError('')
    setReportError('')
    setResult(null)
    updatePreview(URL.createObjectURL(selected))
    setFile(selected)
  }

  const handleInputChange = (event) => {
    selectFile(event.target.files?.[0])
    event.target.value = ''
  }

  const handleDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    if (loading) return
    selectFile(event.dataTransfer.files?.[0])
  }

  const clearSelection = () => {
    setFile(null)
    updatePreview('')
    setResult(null)
    setError('')
    setReportError('')
    setDragging(false)
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const handleAnalyze = async () => {
    if (!file || loading) return
    setError('')
    setReportError('')
    setResult(null)
    setLoading(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const { data } = await api.post('/predict', formData, {
        headers: { 'Content-Type': undefined },
      })
      setResult({
        filename: file.name,
        predictions: normalizePredictions(data),
        recordId: data?.record_id ?? data?.record?.id ?? null,
        predictedClass: data?.predictions?.[0]?.class_name || data?.record?.predicted_class || '',
      })
      loadHistory()
    } catch (err) {
      setError(getErrorMessage(err, 'Could not analyze the leaf image. Please try again.'))
    } finally {
      setLoading(false)
    }
  }

  const handleDownloadReport = async (recordId, filenameHint) => {
    if (!recordId || downloadingReport) return
    setReportError('')
    setDownloadingReport(true)
    try {
      const response = await api.get(`/predictions/${recordId}/report`, {
        responseType: 'blob',
      })
      const contentDisposition = response.headers?.['content-disposition'] || ''
      const match = contentDisposition.match(/filename="?([^";]+)"?/i)
      const filename = match?.[1] || filenameHint || `plantguard_report_${recordId}.pdf`
      triggerBlobDownload(response.data, filename)
    } catch (err) {
      const blobDetail = err?.response?.data
      if (blobDetail instanceof Blob && blobDetail.type.includes('application/json')) {
        try {
          const text = await blobDetail.text()
          const parsed = JSON.parse(text)
          setReportError(parsed?.detail || 'Could not download the PDF report.')
          return
        } catch {
          // fall through
        }
      }
      setReportError(getErrorMessage(err, 'Could not download the PDF report.'))
    } finally {
      setDownloadingReport(false)
    }
  }

  const topPrediction = result?.predictions?.[0] ?? null

  const chartData = useMemo(() => {
    if (!result?.predictions?.length) return []
    return result.predictions.slice(0, 3).map((p) => {
      const fullName = formatClassName(p.className)
      const shortName = fullName.length > 28 ? `${fullName.slice(0, 26)}...` : fullName
      return {
        name: shortName,
        fullName,
        value: Number(p.percent || 0),
      }
    })
  }, [result])

  const stats = useMemo(() => {
    const total = history.length
    const healthy = history.filter((item) => isHealthyClass(item.predicted_class)).length
    const issues = total - healthy
    const recent = history[0] || null
    return { total, healthy, issues, recent }
  }, [history])

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="rounded-3xl bg-gradient-to-br from-leaf-800 via-leaf-700 to-leaf-500 p-7 text-white shadow-sm sm:p-10 dark:from-[#16301f] dark:via-[#1d4a2d] dark:to-[#2d6a42]">
        <p className="text-xs font-semibold uppercase tracking-widest text-leaf-100">
          PlantGuard AI Dashboard
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
          Hello, {displayName}
        </h1>
        <p className="mt-2 max-w-xl text-sm text-leaf-50 sm:text-base">
          AI Plant Disease Detection helps you spot crop issues early. Upload a leaf photo to get a
          prediction, grounded guidance, and a downloadable diagnostic report.
        </p>
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Scans"
          value={historyLoading ? '...' : stats.total}
          hint="All saved predictions"
          tone="leaf"
        />
        <StatCard
          label="Healthy Scans"
          value={historyLoading ? '...' : stats.healthy}
          hint="Detected as healthy"
          tone="leaf"
        />
        <StatCard
          label="Issues Detected"
          value={historyLoading ? '...' : stats.issues}
          hint="Needs attention"
          tone="amber"
        />
        <StatCard
          label="Recent Scan"
          value={
            historyLoading
              ? '...'
              : stats.recent
                ? formatClassName(stats.recent.predicted_class).split(' ').slice(0, 3).join(' ')
                : 'None'
          }
          hint={stats.recent ? formatConfidence(stats.recent.confidence) : 'No scans yet'}
          tone="slate"
        />
      </div>
      {historyError && (
        <p className="mt-3 text-sm text-amber-700 dark:text-amber-300" role="status">
          {historyError}
        </p>
      )}

      <div className="mt-6 grid gap-5 md:grid-cols-3">
        <section className="rounded-2xl border border-leaf-100 bg-white p-6 shadow-sm dark:border-white/10 dark:bg-[#16241b] md:col-span-2">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-leaf-50 dark:bg-leaf-900/30">
              <UploadIcon />
            </span>
            <div>
              <h2 className="text-lg font-semibold text-leaf-900 dark:text-leaf-50">Disease Detection</h2>
              <p className="text-sm text-slate-500 dark:text-slate-400">Upload a leaf photo for AI disease prediction</p>
            </div>
          </div>

          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPT_ATTR}
            onChange={handleInputChange}
            className="sr-only"
            aria-label="Choose a leaf image"
          />

          <div
            onDragOver={(event) => {
              event.preventDefault()
              if (!loading) setDragging(true)
            }}
            onDragLeave={(event) => {
              if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false)
            }}
            onDrop={handleDrop}
            className={`mt-5 rounded-2xl border-2 border-dashed p-5 transition-colors ${
              dragging
                ? 'border-leaf-500 bg-leaf-100/70 dark:border-leaf-400 dark:bg-leaf-900/30'
                : 'border-leaf-200 bg-leaf-50/50 dark:border-white/15 dark:bg-white/[0.02]'
            }`}
          >
            {previewUrl && file ? (
              <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
                <img
                  src={previewUrl}
                  alt="Selected leaf preview"
                  className="h-40 w-full rounded-xl object-cover ring-1 ring-leaf-200 dark:ring-white/10 sm:w-44"
                />
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold uppercase tracking-widest text-leaf-600 dark:text-leaf-400">
                    Selected image
                  </p>
                  <p className="mt-1 truncate text-sm font-semibold text-leaf-900 dark:text-leaf-50" title={file.name}>
                    {file.name}
                  </p>
                  <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                    {(file.size / 1024).toFixed(1)} KB - JPEG, PNG, or WebP
                  </p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={handleAnalyze}
                      disabled={loading}
                      className="btn-primary"
                    >
                      {loading ? (
                        <>
                          <Spinner />
                          Analyzing...
                        </>
                      ) : (
                        'Analyze Leaf'
                      )}
                    </button>
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      disabled={loading}
                      className="btn-secondary"
                    >
                      Change image
                    </button>
                    <button
                      type="button"
                      onClick={clearSelection}
                      disabled={loading}
                      className="btn-secondary"
                    >
                      Clear
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex min-h-[190px] flex-col items-center justify-center px-6 py-6 text-center">
                <div className="flex h-12 w-12 items-center justify-center rounded-full bg-leaf-100 dark:bg-leaf-900/40">
                  <UploadIcon />
                </div>
                <p className="mt-3 text-sm font-medium text-leaf-800 dark:text-leaf-100">
                  Drag &amp; drop a leaf image here
                </p>
                <p className="mt-1 max-w-sm text-xs text-slate-500 dark:text-slate-400">
                  Accepted formats: JPEG, PNG, and WebP. Or pick a file from your device.
                </p>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={loading}
                  className="btn-secondary mt-4"
                >
                  Choose image
                </button>
              </div>
            )}
          </div>

          {loading && (
            <div
              role="status"
              className="mt-4 flex items-center gap-3 rounded-xl border border-leaf-200 bg-leaf-50 px-4 py-3 text-sm font-medium text-leaf-800 dark:border-leaf-800/50 dark:bg-leaf-900/20 dark:text-leaf-200"
            >
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-leaf-200 border-t-leaf-600 dark:border-white/10 dark:border-t-leaf-400" />
              Analyzing...
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mt-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300"
            >
              {error}
            </div>
          )}

          {result && (
            <div className="mt-5 rounded-2xl border border-leaf-200 bg-leaf-50/60 p-5 dark:border-white/10 dark:bg-white/[0.03]">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-semibold uppercase tracking-widest text-leaf-700 dark:text-leaf-300">
                  Prediction results
                </p>
                <span className="max-w-[220px] truncate text-xs text-slate-500 dark:text-slate-400" title={result.filename}>
                  {result.filename}
                </span>
              </div>

              {topPrediction ? (
                <>
                  <div className="mt-3 grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
                    <div className="rounded-xl border border-leaf-200 bg-white p-4 dark:border-white/10 dark:bg-[#121d16]">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded-full bg-leaf-100 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide text-leaf-800 dark:bg-leaf-900/50 dark:text-leaf-200">
                          Top prediction
                        </span>
                        <span className="text-2xl font-bold text-leaf-700 dark:text-leaf-300">
                          {formatConfidence(topPrediction.confidence)}
                        </span>
                      </div>
                      <p className="mt-2 text-xl font-bold text-leaf-900 dark:text-leaf-50">
                        {formatClassName(topPrediction.className)}
                      </p>
                      <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                        {result.recordId ? 'Saved to your prediction history.' : 'Prediction complete.'}
                      </p>
                      {result.recordId && (
                        <div className="mt-4">
                          <button
                            type="button"
                            onClick={() => handleDownloadReport(result.recordId, `plantguard_report_${result.recordId}.pdf`)}
                            disabled={downloadingReport}
                            className="btn-primary"
                          >
                            {downloadingReport ? 'Preparing PDF...' : 'Download PDF Report'}
                          </button>
                        </div>
                      )}
                    </div>

                    <div className="rounded-xl border border-leaf-200 bg-white p-3 dark:border-white/10 dark:bg-[#121d16]">
                      <p className="px-1 text-xs font-semibold uppercase tracking-widest text-leaf-700 dark:text-leaf-300">
                        Top 3 confidence
                      </p>
                      <div className="mt-2 h-[220px] w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={chartData}
                              dataKey="value"
                              nameKey="name"
                              innerRadius={52}
                              outerRadius={78}
                              paddingAngle={3}
                              stroke={isDark ? '#1f3328' : '#ffffff'}
                              strokeWidth={2}
                            >
                              {chartData.map((entry, index) => (
                                <Cell key={entry.fullName} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                              ))}
                            </Pie>
                            <Tooltip content={<ChartTooltip isDark={isDark} />} />
                            <Legend
                              verticalAlign="bottom"
                              iconType="circle"
                              formatter={(value) => (
                                <span style={{ color: isDark ? '#d7e7dc' : '#334155', fontSize: '11px' }}>{value}</span>
                              )}
                            />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>

                  <div className="mt-5">
                    <h3 className="text-xs font-semibold uppercase tracking-widest text-leaf-700 dark:text-leaf-300">
                      Top {result.predictions.length} predictions
                    </h3>
                    <div className="mt-3 space-y-3">
                      {result.predictions.map((item) => (
                        <div key={`${item.rank}-${item.className}`}>
                          <div className="flex items-baseline justify-between gap-3 text-sm">
                            <span className="font-medium text-leaf-900 dark:text-leaf-50">
                              <span className="mr-2 text-xs font-semibold text-leaf-600 dark:text-leaf-400">
                                #{item.rank}
                              </span>
                              {formatClassName(item.className)}
                            </span>
                            <span className="shrink-0 font-semibold text-leaf-700 dark:text-leaf-300">
                              {formatConfidence(item.confidence)}
                            </span>
                          </div>
                          <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-leaf-100 dark:bg-white/10">
                            <div
                              className="h-full rounded-full bg-leaf-500 transition-all duration-300"
                              style={{ width: `${Math.min(100, Math.max(0, item.percent))}%` }}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="mt-5 rounded-xl border border-leaf-200 bg-white p-4 dark:border-white/10 dark:bg-[#121d16]">
                    <p className="text-xs font-semibold uppercase tracking-widest text-leaf-700 dark:text-leaf-300">
                      Next steps
                    </p>
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                      Ask the AI assistant for grounded treatment guidance, or review your past scans.
                    </p>
                    <div className="mt-3 flex flex-wrap items-center gap-3">
                      {!result.recordId && (
                        <span className="text-xs text-slate-500 dark:text-slate-400">
                          Sign in and run a saved scan to download a PDF report.
                        </span>
                      )}
                      <Link
                        to="/assistant"
                        state={{ diseaseClass: topPrediction.className }}
                        className="btn-secondary"
                      >
                        Ask AI Assistant
                      </Link>
                      <Link to="/history" className="btn-secondary">
                        View history
                      </Link>
                      <button type="button" onClick={clearSelection} className="btn-secondary">
                        Scan another leaf
                      </button>
                    </div>
                    {reportError && (
                      <p className="mt-3 text-sm text-red-700 dark:text-red-300" role="alert">
                        {reportError}
                      </p>
                    )}
                  </div>
                </>
              ) : (
                <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
                  The prediction service did not return any results.
                </p>
              )}
            </div>
          )}
        </section>

        <section className="flex flex-col rounded-2xl border border-leaf-100 bg-white p-6 shadow-sm dark:border-white/10 dark:bg-[#16241b]">
          <h2 className="text-lg font-semibold text-leaf-900 dark:text-leaf-50">Quick links</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Navigate your PlantGuard workspace.</p>
          <div className="mt-5 flex flex-col gap-2.5">
            <Link to="/history" className="btn-secondary justify-start">
              View prediction history
            </Link>
            <Link to="/assistant" className="btn-secondary justify-start">
              Open AI assistant
            </Link>
            <div className="rounded-xl bg-leaf-50 px-3 py-3 text-xs text-leaf-800 dark:bg-leaf-900/25 dark:text-leaf-100">
              <p className="font-semibold">Signed in as</p>
              <p className="mt-1 break-all text-leaf-700 dark:text-leaf-300">{user?.email}</p>
            </div>
            <div className="rounded-xl border border-leaf-100 bg-white px-3 py-3 text-xs text-slate-600 dark:border-white/10 dark:bg-white/[0.02] dark:text-slate-400">
              <p className="font-semibold text-leaf-900 dark:text-leaf-50">Tip</p>
              <p className="mt-1">Download a PDF report after each scan to share results with agronomists or keep records.</p>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
