// pages/ProfilePage.jsx
// Ver y editar el perfil del usuario, incluyendo condiciones médicas
import { useState } from 'react'
import { users } from '../services/api.js'
import { useAuth } from '../context/AuthContext.jsx'
import { Save, Lock, ShieldAlert } from 'lucide-react'

// Toggle de condición médica (HTA, DM2, etc.)
function CondicionToggle({ label, desc, value, onChange }) {
  return (
    <div
      onClick={() => onChange(!value)}
      className={`flex items-start gap-3 p-3 rounded-xl border cursor-pointer transition-colors ${
        value
          ? 'border-red-600 bg-red-900/20'
          : 'border-gray-700 hover:border-gray-600'
      }`}
    >
      <div className={`w-5 h-5 rounded border-2 flex items-center justify-center shrink-0 mt-0.5 transition-colors ${
        value ? 'bg-red-500 border-red-500' : 'border-gray-600'
      }`}>
        {value && <span className="text-white text-xs">✓</span>}
      </div>
      <div>
        <p className={`text-sm font-medium ${value ? 'text-red-300' : 'text-gray-300'}`}>{label}</p>
        <p className="text-xs text-gray-500 mt-0.5">{desc}</p>
      </div>
    </div>
  )
}

export default function ProfilePage() {
  const { user, refreshUser } = useAuth()

  // Estado del formulario inicializado con los datos actuales del usuario
  const [form, setForm] = useState({
    nombre:              user?.nombre || '',
    edad:                user?.edad || '',
    peso_kg:             user?.peso_kg || '',
    altura_cm:           user?.altura_cm || '',
    sexo:                user?.sexo || '',
    objetivo:            user?.objetivo || '',
    // Condiciones médicas (guardrails de la IA)
    tiene_hta:           user?.tiene_hta || false,
    tiene_dm2:           user?.tiene_dm2 || false,
    tiene_erc:           user?.tiene_erc || false,
    tiene_hipotiroidismo: user?.tiene_hipotiroidismo || false,
    obesidad:            user?.obesidad || false,
  })

  // Estado para el cambio de contraseña (formulario separado)
  const [passForm, setPassForm] = useState({ password_actual: '', password_nuevo: '' })

  const [saving, setSaving]   = useState(false)
  const [savingPass, setSavingPass] = useState(false)
  const [msg, setMsg]         = useState('')
  const [passMsg, setPassMsg] = useState('')

  const set  = (k, v) => setForm(p => ({ ...p, [k]: v }))
  const setP = (k, v) => setPassForm(p => ({ ...p, [k]: v }))

  // Guardar cambios del perfil
  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setMsg('')
    try {
      // Construir el objeto solo con los campos que tienen valor
      const payload = {}
      if (form.nombre)    payload.nombre    = form.nombre
      if (form.edad)      payload.edad      = parseInt(form.edad)
      if (form.peso_kg)   payload.peso_kg   = parseFloat(form.peso_kg)
      if (form.altura_cm) payload.altura_cm = parseFloat(form.altura_cm)
      if (form.sexo)      payload.sexo      = form.sexo
      if (form.objetivo)  payload.objetivo  = form.objetivo
      // Condiciones médicas siempre se envían (pueden ser true o false)
      payload.tiene_hta            = form.tiene_hta
      payload.tiene_dm2            = form.tiene_dm2
      payload.tiene_erc            = form.tiene_erc
      payload.tiene_hipotiroidismo = form.tiene_hipotiroidismo
      payload.obesidad             = form.obesidad

      await users.updateMe(payload)
      await refreshUser() // Actualizar el contexto global con los nuevos datos
      setMsg('✓ Perfil actualizado correctamente')
    } catch (err) {
      setMsg(`Error: ${err.message}`)
    } finally {
      setSaving(false)
    }
  }

  // Cambiar contraseña
  const handleChangePass = async (e) => {
    e.preventDefault()
    setSavingPass(true)
    setPassMsg('')
    try {
      await users.changePassword(passForm.password_actual, passForm.password_nuevo)
      setPassForm({ password_actual: '', password_nuevo: '' })
      setPassMsg('✓ Contraseña actualizada. Tus otras sesiones han sido cerradas.')
    } catch (err) {
      setPassMsg(`Error: ${err.message}`)
    } finally {
      setSavingPass(false)
    }
  }

  const inputCls = "w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2.5 text-white text-sm placeholder-gray-500 focus:outline-none focus:border-brand-500 transition-colors"
  const labelCls = "block text-xs text-gray-500 mb-1.5"

  return (
    <div className="p-6 max-w-2xl mx-auto space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white mb-1">Mi perfil</h1>
        <p className="text-gray-400 text-sm">Tu información personal y configuración de salud</p>
      </div>

      {/* ── Datos personales ─────────────────────────────────────────── */}
      <form onSubmit={handleSave} className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
        <h3 className="text-sm font-semibold text-white">Datos personales</h3>

        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2">
            <label className={labelCls}>Nombre completo</label>
            <input className={inputCls} value={form.nombre} onChange={e => set('nombre', e.target.value)} />
          </div>
          <div>
            <label className={labelCls}>Edad</label>
            <input className={inputCls} type="number" min="1" max="120" placeholder="25" value={form.edad} onChange={e => set('edad', e.target.value)} />
          </div>
          <div>
            <label className={labelCls}>Sexo</label>
            <select className={inputCls} value={form.sexo} onChange={e => set('sexo', e.target.value)}>
              <option value="">Seleccionar</option>
              <option value="masculino">Masculino</option>
              <option value="femenino">Femenino</option>
              <option value="otro">Otro</option>
            </select>
          </div>
          <div>
            <label className={labelCls}>Peso (kg)</label>
            <input className={inputCls} type="number" step="0.1" min="1" placeholder="75.5" value={form.peso_kg} onChange={e => set('peso_kg', e.target.value)} />
          </div>
          <div>
            <label className={labelCls}>Altura (cm)</label>
            <input className={inputCls} type="number" step="0.1" min="1" placeholder="175" value={form.altura_cm} onChange={e => set('altura_cm', e.target.value)} />
          </div>
          <div className="col-span-2">
            <label className={labelCls}>Objetivo principal</label>
            <select className={inputCls} value={form.objetivo} onChange={e => set('objetivo', e.target.value)}>
              <option value="">Seleccionar objetivo</option>
              {['bajar peso','subir peso','mantener peso','ganar músculo','mejorar resistencia'].map(o => (
                <option key={o} value={o}>{o.charAt(0).toUpperCase() + o.slice(1)}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Condiciones médicas — afectan los guardrails de la IA */}
        <div>
          <div className="flex items-center gap-2 mb-3">
            <ShieldAlert size={15} className="text-yellow-400" />
            <p className="text-xs font-semibold text-gray-300">Condiciones médicas</p>
          </div>
          <p className="text-xs text-gray-500 mb-3">
            La IA ajusta sus recomendaciones automáticamente según estas condiciones.
          </p>
          <div className="grid grid-cols-2 gap-2">
            {[
              { k: 'tiene_hta',            label: 'Hipertensión (HTA)',     desc: 'La IA bloquea cafeína y estimulantes' },
              { k: 'tiene_dm2',            label: 'Diabetes tipo 2 (DM2)',  desc: 'Control estricto de carga glucémica'  },
              { k: 'tiene_erc',            label: 'Enfermedad renal (ERC)', desc: 'Restricción de proteínas a 0.6g/kg'  },
              { k: 'tiene_hipotiroidismo', label: 'Hipotiroidismo',         desc: 'TMB ajustada -15%'                   },
              { k: 'obesidad',             label: 'Obesidad',               desc: 'Bloqueo de ejercicios de alto impacto'},
            ].map(({ k, label, desc }) => (
              <CondicionToggle
                key={k}
                label={label}
                desc={desc}
                value={form[k]}
                onChange={v => set(k, v)}
              />
            ))}
          </div>
        </div>

        {msg && (
          <p className={`text-sm ${msg.startsWith('✓') ? 'text-brand-400' : 'text-red-400'}`}>{msg}</p>
        )}

        <button
          type="submit"
          disabled={saving}
          className="w-full bg-brand-500 hover:bg-brand-600 disabled:opacity-50 text-white py-2.5 rounded-lg text-sm font-semibold transition-colors flex items-center justify-center gap-2"
        >
          <Save size={15} />
          {saving ? 'Guardando...' : 'Guardar cambios'}
        </button>
      </form>

      {/* ── Cambiar contraseña ───────────────────────────────────────── */}
      <form onSubmit={handleChangePass} className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-3">
        <div className="flex items-center gap-2 mb-1">
          <Lock size={15} className="text-gray-400" />
          <h3 className="text-sm font-semibold text-white">Cambiar contraseña</h3>
        </div>
        <div>
          <label className={labelCls}>Contraseña actual</label>
          <input className={inputCls} type="password" placeholder="••••••••" value={passForm.password_actual} onChange={e => setP('password_actual', e.target.value)} required />
        </div>
        <div>
          <label className={labelCls}>Nueva contraseña</label>
          <input className={inputCls} type="password" placeholder="Mín. 8 caracteres, 1 número" value={passForm.password_nuevo} onChange={e => setP('password_nuevo', e.target.value)} required />
        </div>
        {passMsg && (
          <p className={`text-sm ${passMsg.startsWith('✓') ? 'text-brand-400' : 'text-red-400'}`}>{passMsg}</p>
        )}
        <button
          type="submit"
          disabled={savingPass}
          className="w-full bg-gray-700 hover:bg-gray-600 disabled:opacity-50 text-white py-2.5 rounded-lg text-sm font-semibold transition-colors"
        >
          {savingPass ? 'Actualizando...' : 'Cambiar contraseña'}
        </button>
      </form>

      {/* Info de cuenta (solo lectura) */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Información de cuenta</h3>
        <div className="space-y-2 text-sm">
          <div className="flex justify-between">
            <span className="text-gray-500">Email</span>
            <span className="text-gray-300">{user?.email}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-500">Rol</span>
            <span className="text-gray-300 capitalize">{user?.rol}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-gray-500">Miembro desde</span>
            <span className="text-gray-300">
              {user?.creado_en ? new Date(user.creado_en).toLocaleDateString('es-MX', { day:'numeric', month:'long', year:'numeric' }) : '—'}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}
