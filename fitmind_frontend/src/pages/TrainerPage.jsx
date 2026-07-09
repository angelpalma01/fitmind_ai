// pages/TrainerPage.jsx
// Panel del entrenador: lista de clientes, detalle, asignar planes, generar códigos
import { useEffect, useState } from 'react'
import { trainer } from '../services/api.js'
import { useAuth } from '../context/AuthContext.jsx'
import {
  Users, Copy, Check, ChevronRight, X,
  Flame, Dumbbell, TrendingUp, ClipboardList
} from 'lucide-react'

// Modal para ver el detalle completo de un cliente
function ClientModal({ clientId, onClose }) {
  const [detail, setDetail]   = useState(null)
  const [loading, setLoading] = useState(true)
  const [planForm, setPlanForm] = useState({ tipo: 'entrenamiento', titulo: '', contenido: '' })
  const [savingPlan, setSavingPlan] = useState(false)
  const [planMsg, setPlanMsg] = useState('')

  useEffect(() => {
    trainer.getClientDetail(clientId)
      .then(setDetail)
      .catch(err => alert(err.message))
      .finally(() => setLoading(false))
  }, [clientId])

  const handleAssignPlan = async (e) => {
    e.preventDefault()
    setSavingPlan(true)
    setPlanMsg('')
    try {
      await trainer.assignPlan(
        clientId,
        planForm.tipo,
        planForm.titulo,
        { texto: planForm.contenido }
      )
      setPlanMsg('✓ Plan asignado correctamente')
      setPlanForm({ tipo: 'entrenamiento', titulo: '', contenido: '' })
    } catch (err) {
      setPlanMsg(`Error: ${err.message}`)
    } finally {
      setSavingPlan(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
      <div className="bg-gray-900 border border-gray-800 rounded-2xl w-full max-w-lg max-h-[85vh] overflow-y-auto">
        {/* Header del modal */}
        <div className="flex items-center justify-between p-5 border-b border-gray-800 sticky top-0 bg-gray-900">
          <h3 className="font-semibold text-white">
            {loading ? 'Cargando...' : detail?.perfil?.nombre}
          </h3>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors">
            <X size={18} />
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center h-40">
            <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : detail && (
          <div className="p-5 space-y-5">
            {/* Resumen del día */}
            <div className="grid grid-cols-3 gap-3">
              {[
                { icon: Flame,    label: 'Kcal hoy',       val: `${detail.calorias_hoy?.toFixed(0)} kcal`, color: 'text-orange-400' },
                { icon: Dumbbell, label: 'Ejercicios hoy', val: detail.ejercicios_hoy,                     color: 'text-blue-400'   },
                { icon: TrendingUp,label:'Adherencia',     val: `${detail.adherencia_porcentaje}%`,         color: 'text-brand-400'  },
              ].map(({ icon: Icon, label, val, color }) => (
                <div key={label} className="bg-gray-800 rounded-xl p-3 text-center">
                  <Icon size={16} className={`${color} mx-auto mb-1`} />
                  <p className={`text-lg font-bold ${color}`}>{val}</p>
                  <p className="text-xs text-gray-500">{label}</p>
                </div>
              ))}
            </div>

            {/* Perfil básico */}
            <div className="bg-gray-800 rounded-xl p-3 space-y-1.5 text-sm">
              {[
                ['Objetivo',   detail.perfil?.objetivo || '—'],
                ['Peso actual',detail.ultimo_peso ? `${detail.ultimo_peso} kg` : '—'],
                ['Email',      detail.perfil?.email],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between">
                  <span className="text-gray-500">{k}</span>
                  <span className="text-gray-300">{v}</span>
                </div>
              ))}
            </div>

            {/* Planes activos */}
            <div className="space-y-2">
              {[
                { label: 'Plan alimentario',    plan: detail.plan_alimentario_activo    },
                { label: 'Plan entrenamiento',  plan: detail.plan_entrenamiento_activo  },
              ].map(({ label, plan }) => (
                <div key={label} className={`p-3 rounded-xl border text-sm ${
                  plan ? 'border-brand-700 bg-brand-900/20' : 'border-gray-700 bg-gray-800'
                }`}>
                  <p className="text-xs text-gray-500 mb-1">{label}</p>
                  {plan ? (
                    <p className="text-white font-medium">{plan.titulo || 'Plan activo'}</p>
                  ) : (
                    <p className="text-gray-500">Sin plan asignado</p>
                  )}
                </div>
              ))}
            </div>

            {/* Formulario para asignar nuevo plan */}
            <form onSubmit={handleAssignPlan} className="space-y-3 border-t border-gray-800 pt-4">
              <p className="text-sm font-semibold text-white flex items-center gap-2">
                <ClipboardList size={15} className="text-brand-400" />
                Asignar nuevo plan
              </p>

              <select
                value={planForm.tipo}
                onChange={e => setPlanForm(p => ({ ...p, tipo: e.target.value }))}
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-brand-500"
              >
                <option value="entrenamiento">Plan de entrenamiento</option>
                <option value="alimentario">Plan alimentario</option>
              </select>

              <input
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500"
                placeholder="Título del plan (ej: Volumen Enero)"
                value={planForm.titulo}
                onChange={e => setPlanForm(p => ({ ...p, titulo: e.target.value }))}
              />

              <textarea
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500 resize-none"
                placeholder="Escribe el contenido del plan aquí..."
                rows={5}
                value={planForm.contenido}
                onChange={e => setPlanForm(p => ({ ...p, contenido: e.target.value }))}
                required
              />

              {planMsg && (
                <p className={`text-sm ${planMsg.startsWith('✓') ? 'text-brand-400' : 'text-red-400'}`}>{planMsg}</p>
              )}

              <button
                type="submit"
                disabled={savingPlan}
                className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white py-2.5 rounded-lg text-sm font-semibold transition-colors"
              >
                {savingPlan ? 'Asignando...' : 'Asignar plan'}
              </button>
            </form>
          </div>
        )}
      </div>
    </div>
  )
}

export default function TrainerPage() {
  const { user }  = useAuth()
  const [clients, setClients]   = useState([])
  const [loading, setLoading]   = useState(true)
  const [invite, setInvite]     = useState(null)   // Código de invitación generado
  const [copied, setCopied]     = useState(false)  // Estado del botón copiar
  const [selectedId, setSelectedId] = useState(null) // Cliente seleccionado en el modal

  useEffect(() => {
    trainer.getClients()
      .then(setClients)
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  // Generar código de invitación
  const handleGenerateInvite = async () => {
    try {
      const data = await trainer.createInvite()
      setInvite(data)
      setCopied(false)
    } catch (err) {
      alert(err.message)
    }
  }

  // Copiar código al portapapeles
  const handleCopy = () => {
    if (!invite) return
    navigator.clipboard.writeText(invite.codigo)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white mb-1">Panel del entrenador</h1>
        <p className="text-gray-400 text-sm">Gestiona tus clientes y asigna planes personalizados</p>
      </div>

      {/* Generar código de invitación */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 mb-6">
        <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
          <Users size={15} className="text-brand-400" />
          Invitar nuevo cliente
        </h3>
        <p className="text-xs text-gray-500 mb-3">
          Genera un código de invitación y compártelo con tu cliente. Válido por 48 horas.
        </p>

        {invite ? (
          <div className="space-y-2">
            <div className="flex items-center gap-2 bg-gray-800 rounded-lg px-4 py-3">
              <span className="font-mono text-xl font-bold text-brand-400 tracking-widest flex-1">
                {invite.codigo}
              </span>
              <button
                onClick={handleCopy}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                  copied
                    ? 'bg-brand-500 text-white'
                    : 'bg-gray-700 hover:bg-gray-600 text-gray-300'
                }`}
              >
                {copied ? <Check size={13} /> : <Copy size={13} />}
                {copied ? 'Copiado' : 'Copiar'}
              </button>
            </div>
            <p className="text-xs text-gray-600">
              Expira: {new Date(invite.expira_en).toLocaleString('es-MX')}
            </p>
          </div>
        ) : (
          <button
            onClick={handleGenerateInvite}
            className="w-full bg-brand-500 hover:bg-brand-600 text-white py-2.5 rounded-lg text-sm font-semibold transition-colors"
          >
            Generar código de invitación
          </button>
        )}

        {invite && (
          <button
            onClick={handleGenerateInvite}
            className="mt-2 w-full bg-gray-800 hover:bg-gray-700 text-gray-400 hover:text-white py-2 rounded-lg text-xs transition-colors"
          >
            Generar nuevo código
          </button>
        )}
      </div>

      {/* Lista de clientes */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-800 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            Mis clientes ({clients.length})
          </h3>
        </div>

        {loading ? (
          <div className="flex items-center justify-center h-32">
            <div className="w-7 h-7 border-2 border-brand-500 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : clients.length === 0 ? (
          <div className="text-center py-12 text-gray-500">
            <Users size={32} className="mx-auto mb-2 opacity-40" />
            <p className="text-sm">No tienes clientes aún.</p>
            <p className="text-xs mt-1">Genera un código y compártelo con tu cliente.</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-800">
            {clients.map(client => (
              <button
                key={client.id}
                onClick={() => setSelectedId(client.id)}
                className="w-full flex items-center justify-between px-4 py-3.5 hover:bg-gray-800 transition-colors text-left group"
              >
                <div>
                  <p className="text-sm font-medium text-white">{client.nombre}</p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    {client.objetivo || 'Sin objetivo definido'}
                    {client.peso_kg && ` · ${client.peso_kg} kg`}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  {/* Badge de adherencia */}
                  {client.dias_con_registro_ultimo_mes !== undefined && (
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                      client.dias_con_registro_ultimo_mes >= 20
                        ? 'bg-brand-900 text-brand-400'
                        : client.dias_con_registro_ultimo_mes >= 10
                        ? 'bg-yellow-900 text-yellow-400'
                        : 'bg-red-900 text-red-400'
                    }`}>
                      {client.dias_con_registro_ultimo_mes}/30 días
                    </span>
                  )}
                  <ChevronRight size={16} className="text-gray-600 group-hover:text-gray-400 transition-colors" />
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Modal de detalle del cliente */}
      {selectedId && (
        <ClientModal
          clientId={selectedId}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  )
}
