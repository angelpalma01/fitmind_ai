// App.jsx — Enrutador raíz de FitMind
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext.jsx'

// Páginas
import LoginPage      from './pages/LoginPage.jsx'
import RegisterPage   from './pages/RegisterPage.jsx'
import DashboardPage  from './pages/DashboardPage.jsx'
import NutritionPage  from './pages/NutritionPage.jsx'
import ExercisePage   from './pages/ExercisePage.jsx'
import ProgressPage   from './pages/ProgressPage.jsx'
import ChatPage       from './pages/ChatPage.jsx'
import ProfilePage    from './pages/ProfilePage.jsx'
import TrainerPage    from './pages/TrainerPage.jsx'

// Layout con sidebar
import AppLayout from './components/AppLayout.jsx'

// Spinner de carga inicial
function LoadingScreen() {
  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center">
      <div className="text-center">
        <div className="w-10 h-10 border-2 border-brand-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
        <p className="text-gray-400 text-sm">Cargando FitMind...</p>
      </div>
    </div>
  )
}

// Guard: redirige al login si no está autenticado
function PrivateRoute({ children, requiredRol }) {
  const { user, rol, loading } = useAuth()
  if (loading) return <LoadingScreen />
  if (!user) return <Navigate to="/login" replace />
  if (requiredRol && rol !== requiredRol) return <Navigate to="/dashboard" replace />
  return children
}

// Guard: redirige al dashboard si ya está autenticado
function PublicRoute({ children }) {
  const { user, rol, loading } = useAuth()
  if (loading) return <LoadingScreen />
  if (user) {
    // Redirigir según el rol
    return <Navigate to={rol === 'entrenador' ? '/trainer' : '/dashboard'} replace />
  }
  return children
}

function AppRoutes() {
  return (
    <Routes>
      {/* Rutas públicas — solo accesibles sin sesión */}
      <Route path="/login"    element={<PublicRoute><LoginPage /></PublicRoute>} />
      <Route path="/register" element={<PublicRoute><RegisterPage /></PublicRoute>} />

      {/* Rutas de usuario — requieren sesión con rol "usuario" */}
      <Route element={<PrivateRoute><AppLayout /></PrivateRoute>}>
        <Route path="/dashboard"  element={<DashboardPage />} />
        <Route path="/nutrition"  element={<NutritionPage />} />
        <Route path="/exercise"   element={<ExercisePage />} />
        <Route path="/progress"   element={<ProgressPage />} />
        <Route path="/chat"       element={<ChatPage />} />
        <Route path="/profile"    element={<ProfilePage />} />
      </Route>

      {/* Rutas del entrenador — requieren rol "entrenador" */}
      <Route element={<PrivateRoute requiredRol="entrenador"><AppLayout isTrainer /></PrivateRoute>}>
        <Route path="/trainer" element={<TrainerPage />} />
      </Route>

      {/* Ruta raíz → redirigir según estado */}
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      {/* 404 → dashboard */}
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    // BrowserRouter provee el contexto de enrutamiento
    <BrowserRouter>
      {/* AuthProvider envuelve todo para que useAuth() funcione en cualquier componente */}
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}
