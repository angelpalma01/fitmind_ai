// pages/DashboardPage.jsx
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { dashboard, weight } from '../services/api.js'
import { useAuth } from '../context/AuthContext.jsx'
import { Flame, Dumbbell, Scale, TrendingUp, AlertTriangle, Plus, MessageCircle } from 'lucide-react'

// Tarjeta de métrica reutilizable
function MetricCard({ icon: Icon, label, value, unit, color = 'brand', sub }) {
  const colors = {
    brand:  'bg-brand-500/10 text-brand-400',
    orange: 'bg-orange-500/10 text-orange-400',
    blue:   'bg-blue-500/10 text-blue-400',
    purple: 'bg-purple-500/10 text-purple-400',
  }
  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
      <div className={`w-9 h-9 rounded-lg flex items-center justify-center mb-3 ${colors[color]}`}>
        <Icon size={18} />
      </div>
      <p className="text-xs text-gray-500 mb-1">{label}</p>
      <p className="text-2xl font-bold text-white">
        {value ?? '—'}
        {unit && <span className="text-sm font-normal text-gray-400 ml-1">{unit}</span>}
      </p>
      {sub && <p className="text-xs text-gray-500 mt-1">{sub}</p>}
    </div>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const [data, setData]     = useState(null)
  const [loading, setLoading] = useState(true)
  const [pesoInput, setPesoInput] = useState('')
  const [savingPeso, setSavingPeso] = useState(false)

  useEffect(() => {
    dashboard.get()
      .then(setData)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  const handleLogWeight = async (e) => {
    e.preventDefault()
    if (!pesoInput) return
    setSavingPeso(true)
    try {
      await weight.logWeight(parseFloat(pesoInput))
      const updated = await dashboard.get()
      setData(updated)
      setPesoInput('')
    } catch (err) {
      alert(err.message)
    } finally {
      setSavingPeso(false)
    }
  }

  if (loading) return (
    <div className="flex items-center justify-center h-full min-h-screen">
      <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
    </div>
  )

  const balance = data?.balance_calorico ?? 0

  return (
    <div className="p-6 max-w-4xl mx-auto">
      {/* Header */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">
          Hola, {user?.nombre?.split(' ')[0]} 👋
        </h1>
        <p className="text-gray-400 text-sm mt-1">
          {new Date().toLocaleDateString('es-MX', { weekday: 'long', day: 'numeric', month: 'long' })}
        </p>
      </div>

      {/* Alerta de meseta */}
      {data?.alerta_meseta && (
        <div className="mb-5 p-4 bg-yellow-900/30 border border-yellow-700 rounded-xl flex gap-3">
          <AlertTriangle size={18} className="text-yellow-400 shrink-0 mt-0.5" />
          <div>
            <p className="text-yellow-300 font-medium text-sm">Posible estancamiento detectado</p>
            <p className="text-yellow-400/70 text-xs mt-0.5">
              Tu peso no ha cambiado en 14+ días. Considera un descanso de dieta de 48-72h. Pregúntale a la IA.
            </p>
          </div>
        </div>
      )}

      {/* Métricas principales */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        <MetricCard
          icon={Flame} label="Calorías consumidas"
          value={data?.calorias_consumidas?.toFixed(0)}
          unit="kcal" color="orange"
        />
        <MetricCard
          icon={Dumbbell} label="Calorías quemadas"
          value={data?.calorias_quemadas?.toFixed(0)}
          unit="kcal" color="blue"
        />
        <MetricCard
          icon={TrendingUp} label="Balance calórico"
          value={balance > 0 ? `+${balance.toFixed(0)}` : balance.toFixed(0)}
          unit="kcal" color={balance > 0 ? 'brand' : 'purple'}
          sub={balance > 200 ? 'Superávit' : balance < -200 ? 'Déficit' : 'Equilibrado'}
        />
        <MetricCard
          icon={Scale} label="TMB estimada"
          value={data?.tmb_estimada?.toFixed(0)}
          unit="kcal" color="brand"
          sub="Mifflin-St Jeor"
        />
      </div>

      {/* Macros del día */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-5">
        <h3 className="text-sm font-semibold text-gray-300 mb-3">Macros de hoy</h3>
        <div className="grid grid-cols-3 gap-3">
          {[
            { label: 'Proteínas', val: data?.proteinas_g, color: 'bg-blue-500' },
            { label: 'Carbos',    val: data?.carbohidratos_g, color: 'bg-yellow-500' },
            { label: 'Grasas',    val: data?.grasas_g, color: 'bg-orange-500' },
          ].map(({ label, val, color }) => (
            <div key={label} className="text-center">
              <div className={`w-2 h-2 ${color} rounded-full mx-auto mb-1`} />
              <p className="text-lg font-bold text-white">{val?.toFixed(1) ?? '0'}g</p>
              <p className="text-xs text-gray-500">{label}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Registrar peso rápido */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-5">
        <h3 className="text-sm font-semibold text-gray-300 mb-3">Registrar peso hoy</h3>
        <form onSubmit={handleLogWeight} className="flex gap-2">
          <input
            type="number" step="0.1" min="1" max="500"
            value={pesoInput}
            onChange={e => setPesoInput(e.target.value)}
            placeholder="74.5 kg"
            className="flex-1 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-brand-500"
          />
          <button
            type="submit"
            disabled={savingPeso || !pesoInput}
            className="bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-1"
          >
            <Plus size={15} />
            {savingPeso ? '...' : 'Guardar'}
          </button>
        </form>
      </div>

      {/* Accesos rápidos */}
      <div className="grid grid-cols-2 gap-3">
        <Link
          to="/nutrition"
          className="bg-gray-900 border border-gray-800 hover:border-brand-600 rounded-xl p-4 transition-colors group"
        >
          <p className="text-brand-400 font-semibold text-sm group-hover:text-brand-300">+ Registrar comida</p>
          <p className="text-xs text-gray-500 mt-1">{data?.calorias_consumidas?.toFixed(0) ?? 0} kcal hoy</p>
        </Link>
        <Link
          to="/exercise"
          className="bg-gray-900 border border-gray-800 hover:border-blue-600 rounded-xl p-4 transition-colors group"
        >
          <p className="text-blue-400 font-semibold text-sm group-hover:text-blue-300">+ Registrar ejercicio</p>
          <p className="text-xs text-gray-500 mt-1">{data?.ejercicios_registrados ?? 0} ejercicios hoy</p>
        </Link>
        <Link
          to="/chat"
          className="bg-gray-900 border border-gray-800 hover:border-purple-600 rounded-xl p-4 col-span-2 transition-colors group flex items-center gap-3"
        >
          <MessageCircle size={20} className="text-purple-400" />
          <div>
            <p className="text-purple-400 font-semibold text-sm group-hover:text-purple-300">Preguntarle a la IA</p>
            <p className="text-xs text-gray-500">"¿Qué me toca entrenar hoy?", "¿Cuánto protein necesito?"</p>
          </div>
        </Link>
      </div>
    </div>
  )
}
