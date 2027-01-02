import { Link, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import { useTheme } from '../context/ThemeContext.jsx'

function LeafMark() {
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6 text-leaf-600 dark:text-leaf-400" fill="none" aria-hidden="true">
      <path
        d="M20 4c-8.5 0-15 3.8-15 11a5 5 0 0 0 5 5c7.2 0 10-6.5 10-16Z"
        fill="currentColor"
        opacity="0.18"
      />
      <path
        d="M20 4C11.5 4 5 7.8 5 15a5 5 0 0 0 5 5c7.2 0 10-6.5 10-16Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M5 20c2.5-4.5 6-7.8 11-10"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  )
}

function SunIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="4" stroke="currentColor" strokeWidth="1.8" />
      <path d="M12 2.5v2.5M12 19v2.5M4.2 4.2l1.8 1.8M18 18l1.8 1.8M2.5 12H5M19 12h2.5M4.2 19.8 6 18M18 6l1.8-1.8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}

function MoonIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" aria-hidden="true">
      <path
        d="M20.2 14.7A8 8 0 0 1 9.3 3.8 7 7 0 1 0 20.2 14.7Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export default function Navbar() {
  const { user, logout } = useAuth()
  const { isDark, toggleTheme } = useTheme()
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  const navLinkClass = ({ isActive }) =>
    [
      'rounded-lg px-3 py-2 text-sm font-medium transition-colors',
      isActive
        ? 'bg-leaf-100 text-leaf-800 dark:bg-leaf-900/60 dark:text-leaf-100'
        : 'text-slate-600 hover:bg-leaf-50 hover:text-leaf-700 dark:text-slate-300 dark:hover:bg-white/5 dark:hover:text-leaf-200',
    ].join(' ')

  return (
    <header className="sticky top-0 z-20 border-b border-leaf-100 bg-white/90 backdrop-blur dark:border-white/10 dark:bg-[#121d16]/90">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link to={user ? '/dashboard' : '/login'} className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-leaf-50 ring-1 ring-leaf-200 dark:bg-leaf-900/40 dark:ring-white/10">
            <LeafMark />
          </span>
          <span className="flex flex-col leading-tight">
            <span className="text-base font-bold tracking-tight text-leaf-900 dark:text-leaf-50">PlantGuard AI</span>
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
              AI Plant Disease Detection
            </span>
          </span>
        </Link>

        <nav className="flex flex-wrap items-center gap-1.5" aria-label="Main navigation">
          {user ? (
            <>
              <NavLink to="/dashboard" className={navLinkClass}>
                Dashboard
              </NavLink>
              <NavLink to="/assistant" className={navLinkClass}>
                AI Assistant
              </NavLink>
              <NavLink to="/history" className={navLinkClass}>
                History
              </NavLink>
              <span className="hidden max-w-[160px] truncate px-2 text-sm text-slate-500 dark:text-slate-400 md:inline">
                {user.full_name || user.email}
              </span>
              <button
                type="button"
                onClick={toggleTheme}
                className="ml-1 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-leaf-200 bg-white text-leaf-700 transition-colors hover:bg-leaf-50 dark:border-white/10 dark:bg-white/5 dark:text-amber-300 dark:hover:bg-white/10"
                aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
                title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
              >
                {isDark ? <SunIcon /> : <MoonIcon />}
              </button>
              <button type="button" onClick={handleLogout} className="btn-secondary ml-1">
                Logout
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login" className={navLinkClass}>
                Login
              </NavLink>
              <NavLink to="/register" className="btn-primary ml-1">
                Register
              </NavLink>
              <button
                type="button"
                onClick={toggleTheme}
                className="ml-1 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-leaf-200 bg-white text-leaf-700 transition-colors hover:bg-leaf-50 dark:border-white/10 dark:bg-white/5 dark:text-amber-300 dark:hover:bg-white/10"
                aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
                title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
              >
                {isDark ? <SunIcon /> : <MoonIcon />}
              </button>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
