// pages/NutritionPage.jsx
// Permite registrar alimentos y ver el resumen nutricional del día
import { useEffect, useState } from 'react'
import { nutrition } from '../services/api.js'
import { Plus, Trash2, Flame, ChevronDown, ChevronUp } from 'lucide-react'

// Formulario para registrar un alimento nuevo
function FoodForm({ onSaved }) {
  const [form, setForm] = useState({
    alimento: '', cantidad_g: '', calorias: '',
    proteinas_g: '', carbohidratos_g: '', grasas_g: '',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [showMacros, setShowMacros] = useState(false)

  const set = (k, v) => setForm(p => ({ ...p, [k]: v }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await nutrition.logFood({
        alimento:        form.alimento,
        cantidad_g:      parseFloat(form.cantidad_g),
        calorias:        parseFloat(form.calorias),
        proteinas_g:     parseFloat(form.proteinas_g)     || 0,
        carbohidratos_g: parseFloat(form.carbohidratos_g) || 0,
        grasas_g:        parseFloat(form.grasas_g)        || 0,
      })
      // Limpiar el form y notificar al padre para que recargue
      setForm({ alimento:'', cantidad_g:'', calorias:'', proteinas_g:'', carbohidratos_g:'', grasas_g:'' })
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-5">
      <h3 className="text-sm font-semibold text-white mb-3">Registrar alimento</h3>
      {error && <p className="text-red-400 text-xs mb-3">{error}</p>}

      <form onSubmit={handleSubmit} className="space-y-3">
        {/* Fila principal */}
        <div className="grid grid-cols-3 gap-2">
          <input
            className="col-span-3 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
            placeholder="Nombre del alimento"
            value={form.alimento}
            onChange={e => set('alimento', e.target.value)}
            required
          />
          <input
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
            placeholder="Cantidad (g)"
            type="number" min="0" step="0.1"
            value={form.cantidad_g}
            onChange={e => set('cantidad_g', e.target.value)}
            required
          />
          <input
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
            placeholder="Calorías"
            type="number" min="0"
            value={form.calorias}
            onChange={e => set('calorias', e.target.value)}
            required
          />
          <button
            type="submit"
            disabled={loading}
            className="bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white rounded-lg text-sm font-medium transition-colors flex items-center justify-center gap-1"
          >
            <Plus size={15} />
            {loading ? '...' : 'Agregar'}
          </button>
        </div>

        {/* Macros opcionales (toggle) */}
        <button
          type="button"
          onClick={() => setShowMacros(p => !p)}
          className="text-xs text-gray-500 hover:text-gray-300 flex items-center gap-1 transition-colors"
        >
          {showMacros ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          {showMacros ? 'Ocultar macros' : 'Agregar macros (opcional)'}
        </button>

        {showMacros && (
          <div className="grid grid-cols-3 gap-2">
            {[
              { k: 'proteinas_g',     p: 'Proteínas (g)' },
              { k: 'carbohidratos_g', p: 'Carbos (g)'     },
              { k: 'grasas_g',        p: 'Grasas (g)'     },
            ].map(({ k, p }) => (
              <input
                key={k}
                className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
                placeholder={p}
                type="number" min="0" step="0.1"
                value={form[k]}
                onChange={e => set(k, e.target.value)}
              />
            ))}
          </div>
        )}
      </form>
    </div>
  )
}

// Fila individual de alimento en la lista
function FoodRow({ item, onDelete }) {
  const [deleting, setDeleting] = useState(false)

  const handleDelete = async () => {
    setDeleting(true)
    try {
      await nutrition.deleteFood(item.id)
      onDelete()
    } catch (err) {
      alert(err.message)
      setDeleting(false)
    }
  }

  return (
    <div className="flex items-center justify-between py-3 border-b border-gray-800 last:border-0">
      <div className="min-w-0">
        <p className="text-sm font-medium text-white truncate">{item.alimento}</p>
        <p className="text-xs text-gray-500 mt-0.5">
          {item.cantidad_g}g
          {item.proteinas_g > 0 && ` · P: ${item.proteinas_g}g`}
          {item.carbohidratos_g > 0 && ` · C: ${item.carbohidratos_g}g`}
          {item.grasas_g > 0 && ` · G: ${item.grasas_g}g`}
        </p>
      </div>
      <div className="flex items-center gap-3 ml-3 shrink-0">
        <span className="text-sm font-semibold text-orange-400">{item.calorias} kcal</span>
        <button
          onClick={handleDelete}
          disabled={deleting}
          className="text-gray-600 hover:text-red-400 transition-colors disabled:opacity-40"
        >
          <Trash2 size={15} />
        </button>
      </div>
    </div>
  )
}

export default function NutritionPage() {
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const data = await nutrition.getToday()
      setSummary(data)
    } catch (err) {
      console.error(err)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  return (
    <div className="p-6 max-w-2xl mx-auto">
      <h1 className="text-2xl font-bold text-white mb-1">Nutrición</h1>
      <p className="text-gray-400 text-sm mb-6">Registro de comidas de hoy</p>

      {/* Formulario de registro */}
      <FoodForm onSaved={load} />

      {/* Totales del día */}
      {summary && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-4">
          <div className="flex items-center gap-2 mb-3">
            <Flame size={16} className="text-orange-400" />
            <span className="text-sm font-semibold text-white">Total del día</span>
          </div>
          <div className="grid grid-cols-4 gap-3 text-center">
            {[
              { label: 'Calorías',  val: `${summary.total_calorias?.toFixed(0)} kcal`, color: 'text-orange-400' },
              { label: 'Proteínas', val: `${summary.total_proteinas_g?.toFixed(1)}g`,  color: 'text-blue-400'   },
              { label: 'Carbos',    val: `${summary.total_carbohidratos_g?.toFixed(1)}g`, color: 'text-yellow-400' },
              { label: 'Grasas',   val: `${summary.total_grasas_g?.toFixed(1)}g`,    color: 'text-red-400'    },
            ].map(({ label, val, color }) => (
              <div key={label}>
                <p className={`text-lg font-bold ${color}`}>{val}</p>
                <p className="text-xs text-gray-500">{label}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Lista de comidas */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
        <h3 className="text-sm font-semibold text-gray-300 mb-2">Alimentos registrados</h3>
        {loading ? (
          <p className="text-gray-500 text-sm py-4 text-center">Cargando...</p>
        ) : !summary?.comidas?.length ? (
          <p className="text-gray-500 text-sm py-4 text-center">No hay alimentos registrados hoy.</p>
        ) : (
          summary.comidas.map(item => (
            <FoodRow key={item.id} item={item} onDelete={load} />
          ))
        )}
      </div>
    </div>
  )
}
