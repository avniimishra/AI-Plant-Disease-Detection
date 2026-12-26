import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import api, { TOKEN_KEY, USER_KEY } from '../api/client.js'

const AuthContext = createContext(null)

function readStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    localStorage.removeItem(USER_KEY)
    return null
  }
}

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY))
  const [user, setUser] = useState(() => readStoredUser())
  const [loading, setLoading] = useState(Boolean(localStorage.getItem(TOKEN_KEY)))

  const clearSession = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
    setToken(null)
    setUser(null)
  }, [])

  // Validate any persisted token and load the current user on mount.
  useEffect(() => {
    let active = true
    const storedToken = localStorage.getItem(TOKEN_KEY)

    if (!storedToken) {
      return undefined
    }

    api
      .get('/auth/me')
      .then(({ data }) => {
        if (!active) return
        setUser(data)
        localStorage.setItem(USER_KEY, JSON.stringify(data))
      })
      .catch(() => {
        if (!active) return
        clearSession()
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [clearSession])

  const login = useCallback(async (email, password) => {
    const { data } = await api.post('/auth/login', { email, password })
    const accessToken = data.access_token
    localStorage.setItem(TOKEN_KEY, accessToken)
    setToken(accessToken)

    try {
      const me = await api.get('/auth/me')
      localStorage.setItem(USER_KEY, JSON.stringify(me.data))
      setUser(me.data)
      return me.data
    } catch (error) {
      clearSession()
      throw error
    }
  }, [clearSession])

  const register = useCallback(async (fullName, email, password) => {
    const { data } = await api.post('/auth/register', {
      full_name: fullName,
      email,
      password,
    })
    return data
  }, [])

  const logout = useCallback(() => {
    clearSession()
  }, [clearSession])

  const value = useMemo(
    () => ({ user, token, loading, login, register, logout }),
    [user, token, loading, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
