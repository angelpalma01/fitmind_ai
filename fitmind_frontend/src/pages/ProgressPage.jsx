// pages/ProgressPage.jsx
// Muestra la gráfica de peso y el historial calórico usando Recharts
import { useEffect, useState } from 'react'
import { weight, nutrition } from '../services/api.js'
import {
  LineChart, Line, BarChart, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts'
import { TrendingUp, TrendingDown, Minus } from 'lucide-react'

// Tooltip personalizado para las gráficas
function CustomTooltip({ active, payload, label, unit }) {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm shadow-xl">
      <p className="text-gray-400 text-xs mb-1">{label}</p>
      <p className="text-white font-semibold">{payload[0].value} {unit}</p>
    </div>
  )
}

export default function ProgressPage() {
  const [weightData, setWeightData]   = useState([])
  const [calData, setCalData]         = useState([])
  const [loading, setLoading]         = useState(true)
  const [diasPeso, setDiasPeso]       = useState(30)
  const [diasCal, setDiasCal]         = useState(14)

  useEffect(() => {
    const fetchAll = async () => {
      setLoading(true)
      try {
        const [w, c] = await Promise.all([
          weight.getHistory(diasPeso),
          nutrition.getHistory(diasCal),
        ])
        // Formatear fechas para las gráficas (día/mes)
        setWeightData(w.map(r => ({
          fecha: new Date(r.fecha).toLocaleDateString('es-MX', { day:'2-digit', month:'short' }),
          peso:  parseFloat(r.peso_kg),
        })))
        setCalData(c.map(r => ({
          fecha: new Date(r.fecha).toLocaleDateString('es-MX', { day:'2-digit', month:'short' }),
          calorias: parseFloat(r.total_calorias || r.calorias_consumidas || 0),
        })).reverse()) // Revertir para orden cronológico
      } catch (err) {
        console.error(err)
      } finally {
        setLoading(false)
      }
    }
    fetchAll()
  }, [diasPeso, diasCal])

  // Calcular tendencia del peso
  const tendenciaPeso = () => {
    if (weightData.length < 2) return null
    const diff = weightData[weightData.length - 1].peso - weightData[0].peso
    return diff
  }

  const diff = tendenciaPeso()

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <h1 className="text-2xl font-bold text-white mb-1">Progreso</h1>
      <p className="text-gray-400 text-sm mb-6">Seguimiento de peso y calorías</p>

      {loading ? (
        <div className="flex items-center justify-center h-40">
          <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
        </div>
      ) : (
        <>
          {/* ── Gráfica de peso ─────────────────────────────────────────── */}
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-5">
            {/* Header con selector de días */}
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-sm font-semibold text-white">Historial de peso</h3>
                {diff !== null && (
                  <div className={`flex items-center gap-1 mt-1 text-xs ${
                    diff < 0 ? 'text-brand-400' : diff > 0 ? 'text-red-400' : 'text-gray-400'
                  }`}>
                    {diff < 0 ? <TrendingDown size={12} /> : diff > 0 ? <TrendingUp size={12} /> : <Minus size={12} />}
                    {diff > 0 ? '+' : ''}{diff.toFixed(1)} kg en {diasPeso} días
                  </div>
                )}
              </div>
              <select
                value={diasPeso}
                onChange={e => setDiasPeso(Number(e.target.value))}
                className="bg-gray-800 border border-gray-700 rounded-lg px-2 py-1 text-white text-xs focus:outline-none"
              >
                {[7, 14, 30, 90].map(d => <option key={d} value={d}>{d} días</option>)}
              </select>
            </div>

            {weightData.length === 0 ? (
              <p className="text-gray-500 text-sm text-center py-8">
                No hay registros de peso aún. Registra tu peso desde el Dashboard.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={200}>
                <LineChart data={weightData} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                  <XAxis
                    dataKey="fecha"
                    tick={{ fill: '#6b7280', fontSize: 11 }}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    tick={{ fill: '#6b7280', fontSize: 11 }}
                    domain={['auto', 'auto']}
                  />
                  <Tooltip content={<CustomTooltip unit="kg" />} />
                  <Line
                    type="monotone"
                    dataKey="peso"
                    stroke="#22c55e"
                    strokeWidth={2}
                    dot={{ fill: '#22c55e', r: 3, strokeWidth: 0 }}
                    activeDot={{ r: 5 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>

          {/* ── Gráfica de calorías ─────────────────────────────────────── */}
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-sm font-semibold text-white">Calorías consumidas</h3>
              <select
                value={diasCal}
                onChange={e => setDiasCal(Number(e.target.value))}
                className="bg-gray-800 border border-gray-700 rounded-lg px-2 py-1 text-white text-xs focus:outline-none"
              >
                {[7, 14, 30].map(d => <option key={d} value={d}>{d} días</option>)}
              </select>
            </div>

            {calData.length === 0 ? (
              <p className="text-gray-500 text-sm text-center py-8">
                No hay registros de calorías aún. Empieza registrando tus comidas.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={calData} margin={{ top: 5, right: 5, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                  <XAxis
                    dataKey="fecha"
                    tick={{ fill: '#6b7280', fontSize: 11 }}
                    interval="preserveStartEnd"
                  />
                  <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} />
                  <Tooltip content={<CustomTooltip unit="kcal" />} />
                  <Bar dataKey="calorias" fill="#f97316" radius={[4, 4, 0, 0]} maxBarSize={30} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </>
      )}
    </div>
  )
}
