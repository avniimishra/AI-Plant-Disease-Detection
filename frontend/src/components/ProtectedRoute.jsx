import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'

export default function ProtectedRoute({ children }) {
  const { user, token, loading } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center">
        <div className="flex items-center gap-3 text-sm font-medium text-leaf-700 dark:text-leaf-300">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-leaf-200 border-t-leaf-600 dark:border-white/10 dark:border-t-leaf-400" />
          Loading your session...
        </div>
      </div>
    )
  }

  if (!user || !token) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return children
}
