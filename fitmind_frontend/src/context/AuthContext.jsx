// context/AuthContext.jsx
// ========================
// Contexto global de autenticación.
// Provee: usuario actual, rol, funciones de login/logout
// Cualquier componente puede leer el auth con: const { user, rol, login, logout } = useAuth()

import { createContext, useContext, useState, useEffect, useCallback } from 'react'
import { auth as authApi, users as usersApi, setTokens, clearTokens, getRefreshToken } from '../services/api.js'

// Crear el contexto — el valor inicial es null hasta que cargue
const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser]       = useState(null)   // Perfil del usuario autenticado
  const [rol, setRol]         = useState(null)   // "usuario" o "entrenador"
  const [loading, setLoading] = useState(true)   // True mientras verifica la sesión inicial

  // Al montar: verificar si hay sesión activa (hay refresh token guardado)
  useEffect(() => {
    const init = async () => {
      const refresh = getRefreshToken()
      if (!refresh) {
        // No hay sesión guardada → mostrar login
        setLoading(false)
        return
      }
      try {
        // Intentar renovar el access token con el refresh guardado
        const res = await fetch('/api/auth/refresh', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refresh }),
        })
        if (res.ok) {
          const data = await res.json()
          setTokens(data.access_token, null) // Actualizar access token en memoria
          // Cargar el perfil del usuario
          const profile = await usersApi.getMe()
          setUser(profile)
          setRol(profile.rol)
          localStorage.setItem('fm_rol', profile.rol)
        } else {
          clearTokens() // Token expirado → limpiar
        }
      } catch {
        clearTokens()
      } finally {
        setLoading(false)
      }
    }
    init()

    // Escuchar evento de logout forzado (cuando el refresh token expira)
    const handleLogout = () => logout()
    window.addEventListener('auth:logout', handleLogout)
    return () => window.removeEventListener('auth:logout', handleLogout)
  }, [])

  // Iniciar sesión: guarda tokens y carga el perfil
  const login = useCallback(async (email, password) => {
    const data = await authApi.login(email, password)
    setTokens(data.access_token, data.refresh_token)
    localStorage.setItem('fm_rol', data.rol)
    const profile = await usersApi.getMe()
    setUser(profile)
    setRol(data.rol)
    return data.rol // Devolver el rol para que el componente redirija
  }, [])

  // Registrar: igual que login pero llama al endpoint de registro
  const register = useCallback(async (email, password, nombre, rolElegido) => {
    const data = await authApi.register(email, password, nombre, rolElegido)
    setTokens(data.access_token, data.refresh_token)
    localStorage.setItem('fm_rol', data.rol)
    const profile = await usersApi.getMe()
    setUser(profile)
    setRol(data.rol)
    return data.rol
  }, [])

  // Cerrar sesión: revoca el token y limpia el estado
  const logout = useCallback(async () => {
    try { await authApi.logout() } catch { /* Si falla, igual limpiamos */ }
    clearTokens()
    setUser(null)
    setRol(null)
  }, [])

  // Actualizar el perfil local sin hacer nuevo request
  const refreshUser = useCallback(async () => {
    const profile = await usersApi.getMe()
    setUser(profile)
  }, [])

  return (
    <AuthContext.Provider value={{ user, rol, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

// Hook para consumir el contexto fácilmente
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return ctx
}
