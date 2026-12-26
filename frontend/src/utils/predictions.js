/**
 * Formatting helpers for prediction labels, confidences, and timestamps.
 *
 * Backend class names use the PlantVillage convention, e.g.
 * "Tomato___Early_blight" or "Corn_(maize)___Common_rust_", and confidences
 * are probabilities in the range 0..1.
 */

export function formatClassName(className) {
  if (typeof className !== 'string' || !className.trim()) return 'Unknown'
  return className
    .replace(/___/g, ' ')
    .replace(/_/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

export function toConfidencePercent(confidence) {
  if (confidence === null || confidence === undefined || confidence === '') return null
  const value = Number(confidence)
  if (!Number.isFinite(value)) return null
  return value >= 0 && value <= 1 ? value * 100 : value
}

export function formatConfidence(confidence) {
  const percent = toConfidencePercent(confidence)
  return percent === null ? '—' : `${percent.toFixed(1)}%`
}

export function formatTimestamp(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString()
}

export function normalizePredictions(data) {
  const raw = Array.isArray(data?.predictions)
    ? data.predictions
    : Array.isArray(data?.top_k)
      ? data.top_k
      : []

  return raw
    .filter((item) => item && typeof item === 'object')
    .map((item, index) => ({
      rank: item.rank != null && Number.isFinite(Number(item.rank)) ? Number(item.rank) : index + 1,
      className: item.class_name || item.className || item.predicted_class || '',
      confidence: item.confidence,
      percent: toConfidencePercent(item.confidence) ?? 0,
    }))
    .sort((a, b) => a.rank - b.rank)
}
