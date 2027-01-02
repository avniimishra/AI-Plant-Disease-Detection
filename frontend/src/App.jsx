import { Navigate, Route, Routes } from 'react-router-dom'
import Navbar from './components/Navbar.jsx'
import ProtectedRoute from './components/ProtectedRoute.jsx'
import { useAuth } from './context/AuthContext.jsx'
import AssistantPage from './pages/AssistantPage.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import HistoryPage from './pages/HistoryPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import RegisterPage from './pages/RegisterPage.jsx'

export default function App() {
  const { user, token, loading } = useAuth()

  return (
    <div className="flex min-h-screen flex-col bg-[#f6faf6] text-[#1f3326] transition-colors dark:bg-[#0f1a13] dark:text-[#e6f2e9]">
      <Navbar />
      <main className="flex-1">
        <Routes>
          <Route
            path="/login"
            element={user && token ? <Navigate to="/dashboard" replace /> : <LoginPage />}
          />
          <Route
            path="/register"
            element={user && token ? <Navigate to="/dashboard" replace /> : <RegisterPage />}
          />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <DashboardPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/assistant"
            element={
              <ProtectedRoute>
                <AssistantPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/history"
            element={
              <ProtectedRoute>
                <HistoryPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="*"
            element={<Navigate to={!loading && user && token ? '/dashboard' : '/login'} replace />}
          />
        </Routes>
      </main>
      <footer className="border-t border-leaf-100 bg-white py-4 text-center text-xs text-slate-400 dark:border-white/10 dark:bg-[#121d16] dark:text-slate-500">
        PlantGuard AI - AI Plant Disease Detection
      </footer>
    </div>
  )
}
