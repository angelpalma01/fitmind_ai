// components/AppLayout.jsx
// Layout principal con sidebar lateral y área de contenido
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext.jsx'
import {
  LayoutDashboard, Salad, Dumbbell, TrendingUp,
  MessageCircle, User, LogOut, Users, Zap
} from 'lucide-react'

// Navegación para usuarios normales
const USER_NAV = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/nutrition',  icon: Salad,           label: 'Nutrición'  },
  { to: '/exercise',   icon: Dumbbell,        label: 'Ejercicio'  },
  { to: '/progress',   icon: TrendingUp,      label: 'Progreso'   },
  { to: '/chat',       icon: MessageCircle,   label: 'Chat IA'    },
  { to: '/profile',    icon: User,            label: 'Perfil'     },
]

// Navegación para entrenadores
const TRAINER_NAV = [
  { to: '/trainer', icon: Users, label: 'Mis clientes' },
  { to: '/profile', icon: User,  label: 'Perfil'       },
]

export default function AppLayout({ isTrainer = false }) {
  const { user, rol, logout } = useAuth()
  const navigate = useNavigate()
  const nav = rol === 'entrenador' ? TRAINER_NAV : USER_NAV

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <div className="flex min-h-screen bg-gray-950">
      {/* ── Sidebar ───────────────────────────────────────────────────── */}
      <aside className="w-56 bg-gray-900 border-r border-gray-800 flex flex-col shrink-0">
        {/* Logo */}
        <div className="px-5 py-6 border-b border-gray-800">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-brand-500 rounded-lg flex items-center justify-center">
              <Zap size={16} className="text-white" />
            </div>
            <span className="font-bold text-white text-lg tracking-tight">FitMind</span>
          </div>
          {/* Rol badge */}
          <span className={`mt-2 inline-block text-xs px-2 py-0.5 rounded-full font-medium ${
            rol === 'entrenador'
              ? 'bg-purple-900 text-purple-300'
              : 'bg-brand-900 text-brand-400'
          }`}>
            {rol === 'entrenador' ? '🏋️ Entrenador' : '👤 Usuario'}
          </span>
        </div>

        {/* Links de navegación */}
        <nav className="flex-1 px-3 py-4 space-y-1">
          {nav.map(({ to, icon: Icon, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-brand-500 text-white'
                    : 'text-gray-400 hover:text-white hover:bg-gray-800'
                }`
              }
            >
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Usuario + logout */}
        <div className="px-3 py-4 border-t border-gray-800">
          <div className="px-3 py-2 mb-1">
            <p className="text-sm font-medium text-white truncate">{user?.nombre}</p>
            <p className="text-xs text-gray-500 truncate">{user?.email}</p>
          </div>
          <button
            onClick={handleLogout}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium text-gray-400 hover:text-red-400 hover:bg-gray-800 transition-colors"
          >
            <LogOut size={18} />
            Cerrar sesión
          </button>
        </div>
      </aside>

      {/* ── Contenido principal ───────────────────────────────────────── */}
      <main className="flex-1 overflow-auto">
        {/* Outlet renderiza la página activa (Dashboard, Nutrition, etc.) */}
        <Outlet />
      </main>
    </div>
  )
}
