// pages/ExercisePage.jsx
// Registrar ejercicios del día (fuerza o cardio) y ver el resumen
import { useEffect, useState } from 'react'
import { exercise } from '../services/api.js'
import { Plus, Trash2, Dumbbell, Timer } from 'lucide-react'

// Selector de tipo de ejercicio: fuerza o cardio
function TipoSelector({ tipo, onChange }) {
  return (
    <div className="grid grid-cols-2 gap-2 mb-3">
      {['fuerza', 'cardio'].map(t => (
        <button
          key={t}
          type="button"
          onClick={() => onChange(t)}
          className={`py-2 rounded-lg text-sm font-medium transition-colors capitalize ${
            tipo === t
              ? 'bg-brand-500 text-white'
              : 'bg-gray-800 text-gray-400 hover:text-white'
          }`}
        >
          {t === 'fuerza' ? '🏋️ Fuerza' : '🏃 Cardio'}
        </button>
      ))}
    </div>
  )
}

// Formulario de registro de ejercicio
function ExerciseForm({ onSaved }) {
  const [tipo, setTipo]   = useState('fuerza')
  const [form, setForm]   = useState({ ejercicio:'', series:'', repeticiones:'', duracion_min:'', calorias_quemadas:'' })
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState('')

  const set = (k, v) => setForm(p => ({ ...p, [k]: v }))

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await exercise.logExercise({
        ejercicio:         form.ejercicio,
        series:            tipo === 'fuerza' ? parseInt(form.series) || 0 : 0,
        repeticiones:      tipo === 'fuerza' ? parseInt(form.repeticiones) || 0 : 0,
        duracion_min:      tipo === 'cardio'  ? parseFloat(form.duracion_min) || 0 : 0,
        calorias_quemadas: parseFloat(form.calorias_quemadas) || 0,
      })
      setForm({ ejercicio:'', series:'', repeticiones:'', duracion_min:'', calorias_quemadas:'' })
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-5">
      <h3 className="text-sm font-semibold text-white mb-3">Registrar ejercicio</h3>
      {error && <p className="text-red-400 text-xs mb-3">{error}</p>}

      <form onSubmit={handleSubmit} className="space-y-3">
        <TipoSelector tipo={tipo} onChange={setTipo} />

        {/* Nombre del ejercicio */}
        <input
          className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
          placeholder={tipo === 'fuerza' ? 'Ej: Sentadilla con barra' : 'Ej: Caminadora'}
          value={form.ejercicio}
          onChange={e => set('ejercicio', e.target.value)}
          required
        />

        {/* Campos específicos por tipo */}
        <div className="grid grid-cols-3 gap-2">
          {tipo === 'fuerza' ? (
            <>
              <input
                className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
                placeholder="Series"
                type="number" min="0"
                value={form.series}
                onChange={e => set('series', e.target.value)}
                required
              />
              <input
                className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
                placeholder="Reps"
                type="number" min="0"
                value={form.repeticiones}
                onChange={e => set('repeticiones', e.target.value)}
                required
              />
            </>
          ) : (
            <input
              className="col-span-2 bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
              placeholder="Duración (min)"
              type="number" min="0" step="0.5"
              value={form.duracion_min}
              onChange={e => set('duracion_min', e.target.value)}
              required
            />
          )}
          <input
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
            placeholder="kcal quemadas"
            type="number" min="0"
            value={form.calorias_quemadas}
            onChange={e => set('calorias_quemadas', e.target.value)}
          />
        </div>

        <button
          type="submit"
          disabled={loading}
          className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white py-2 rounded-lg text-sm font-medium transition-colors flex items-center justify-center gap-1"
        >
          <Plus size={15} />
          {loading ? 'Guardando...' : 'Registrar ejercicio'}
        </button>
      </form>
    </div>
  )
}

// Fila de ejercicio individual
function ExerciseRow({ item, onDelete }) {
  const [deleting, setDeleting] = useState(false)
  const isCardio = item.duracion_min > 0

  const handleDelete = async () => {
    setDeleting(true)
    try {
      await exercise.deleteExercise(item.id)
      onDelete()
    } catch (err) {
      alert(err.message)
      setDeleting(false)
    }
  }

  return (
    <div className="flex items-center justify-between py-3 border-b border-gray-800 last:border-0">
      <div className="flex items-center gap-3">
        <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${
          isCardio ? 'bg-orange-500/10' : 'bg-blue-500/10'
        }`}>
          {isCardio ? <Timer size={15} className="text-orange-400" /> : <Dumbbell size={15} className="text-blue-400" />}
        </div>
        <div>
          <p className="text-sm font-medium text-white">{item.ejercicio}</p>
          <p className="text-xs text-gray-500 mt-0.5">
            {isCardio
              ? `${item.duracion_min} min`
              : `${item.series} series × ${item.repeticiones} reps`
            }
          </p>
        </div>
      </div>
      <div className="flex items-center gap-3">
        {item.calorias_quemadas > 0 && (
          <span className="text-sm font-semibold text-brand-400">{item.calorias_quemadas} kcal</span>
        )}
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

export default function ExercisePage() {
  const [summary, setSummary] = useState(null)
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const data = await exercise.getToday()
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
      <h1 className="text-2xl font-bold text-white mb-1">Ejercicio</h1>
      <p className="text-gray-400 text-sm mb-6">Registro de entrenamiento de hoy</p>

      <ExerciseForm onSaved={load} />

      {/* Total del día */}
      {summary && (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Dumbbell size={16} className="text-blue-400" />
              <span className="text-sm font-semibold text-white">Total de hoy</span>
            </div>
            <div className="text-right">
              <p className="text-lg font-bold text-brand-400">
                {summary.total_calorias_quemadas?.toFixed(0)} kcal quemadas
              </p>
              <p className="text-xs text-gray-500">{summary.ejercicios?.length ?? 0} ejercicio(s)</p>
            </div>
          </div>
        </div>
      )}

      {/* Lista de ejercicios */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4">
        <h3 className="text-sm font-semibold text-gray-300 mb-2">Ejercicios registrados</h3>
        {loading ? (
          <p className="text-gray-500 text-sm py-4 text-center">Cargando...</p>
        ) : !summary?.ejercicios?.length ? (
          <p className="text-gray-500 text-sm py-4 text-center">No hay ejercicios registrados hoy.</p>
        ) : (
          summary.ejercicios.map(item => (
            <ExerciseRow key={item.id} item={item} onDelete={load} />
          ))
        )}
      </div>
    </div>
  )
}
