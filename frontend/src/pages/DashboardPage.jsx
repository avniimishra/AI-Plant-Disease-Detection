import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-7 w-7 text-leaf-600" fill="none" aria-hidden="true">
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

export default function DashboardPage() {
  const { user } = useAuth()
  const displayName = user?.full_name || user?.email || 'Grower'

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="rounded-3xl bg-gradient-to-br from-leaf-800 via-leaf-700 to-leaf-500 p-7 text-white shadow-sm sm:p-10">
        <p className="text-xs font-semibold uppercase tracking-widest text-leaf-100">
          PlantGuard AI Dashboard
        </p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
          Hello, {displayName}
        </h1>
        <p className="mt-2 max-w-xl text-sm text-leaf-50 sm:text-base">
          AI Plant Disease Detection helps you spot crop issues early. Upload a leaf photo to get a
          prediction and treatment guidance.
        </p>
      </div>

      <div className="mt-6 grid gap-5 md:grid-cols-3">
        <section className="rounded-2xl border border-leaf-100 bg-white p-6 shadow-sm md:col-span-2">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-leaf-50">
              <UploadIcon />
            </span>
            <div>
              <h2 className="text-lg font-semibold text-leaf-900">Disease Detection</h2>
              <p className="text-sm text-slate-500">Image upload &amp; prediction coming next</p>
            </div>
          </div>
          <div className="mt-5 flex min-h-[190px] flex-col items-center justify-center rounded-2xl border-2 border-dashed border-leaf-200 bg-leaf-50/50 px-6 py-8 text-center">
            <p className="text-sm font-medium text-leaf-800">
              Upload workspace ready for Day 10
            </p>
            <p className="mt-1 max-w-sm text-xs text-slate-500">
              This placeholder will host the image picker, preview, and model prediction results.
            </p>
          </div>
        </section>

        <section className="flex flex-col rounded-2xl border border-leaf-100 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-leaf-900">Quick links</h2>
          <p className="mt-1 text-sm text-slate-500">Navigate your PlantGuard workspace.</p>
          <div className="mt-5 flex flex-col gap-2.5">
            <Link to="/history" className="btn-secondary justify-start">
              View prediction history
            </Link>
            <span className="rounded-xl bg-leaf-50 px-3 py-2.5 text-xs text-leaf-800">
              Signed in as {user?.email}
            </span>
          </div>
        </section>
      </div>
    </div>
  )
}
