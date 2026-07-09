// services/api.js
// ================
// Cliente HTTP central para todas las llamadas a la API FitMind.
//
// Patrón:
//   - BASE_URL apunta a /api (el proxy de Vite lo redirige a localhost:8000)
//   - request() es la función base que agrega el JWT automáticamente
//   - Cada módulo (auth, nutrition, etc.) exporta funciones específicas
//
// Manejo de tokens:
//   - El access_token se guarda en memoria (variable del módulo)
//   - El refresh_token se guarda en localStorage (persiste entre recargas)
//   - Si un request falla con 401, intenta refrescar automáticamente

const BASE_URL = '/api' // El proxy de Vite convierte /api → http://localhost:8000

// Access token en memoria (más seguro que localStorage para tokens de corta vida)
let accessToken = null

// ── Gestión de tokens ──────────────────────────────────────────────────────────

export function setTokens(access, refresh) {
  // Guarda el access token en memoria
  accessToken = access
  // Guarda el refresh token en localStorage para que sobreviva recargas de página
  if (refresh) localStorage.setItem('fm_refresh', refresh)
}

export function clearTokens() {
  // Borra ambos tokens al hacer logout
  accessToken = null
  localStorage.removeItem('fm_refresh')
  localStorage.removeItem('fm_rol')
}

export function getRefreshToken() {
  return localStorage.getItem('fm_refresh')
}

export function getStoredRol() {
  return localStorage.getItem('fm_rol')
}

// ── Función base de request ────────────────────────────────────────────────────

async function request(path, options = {}, retry = true) {
  const headers = {
    'Content-Type': 'application/json',
    ...options.headers,
  }

  // Agregar el JWT al header si tenemos un access token
  if (accessToken) {
    headers['Authorization'] = `Bearer ${accessToken}`
  }

  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
  })

  // Si el token expiró (401), intentar refrescar automáticamente una sola vez
  if (res.status === 401 && retry) {
    const refreshed = await tryRefreshToken()
    if (refreshed) {
      // Reintentar el request original con el nuevo token (retry=false para no buclear)
      return request(path, options, false)
    } else {
      // No se pudo refrescar → limpiar tokens y disparar evento de logout
      clearTokens()
      window.dispatchEvent(new Event('auth:logout'))
      throw new Error('Sesión expirada. Inicia sesión de nuevo.')
    }
  }

  // Si el server devuelve 204 No Content, no hay body que parsear
  if (res.status === 204) return null

  const data = await res.json()

  // Si el status no es exitoso (2xx), lanzar el error con el mensaje del servidor
  if (!res.ok) {
    const msg = typeof data.detail === 'string'
      ? data.detail
      : JSON.stringify(data.detail)
    throw new Error(msg || `Error ${res.status}`)
  }

  return data
}

// Intenta renovar el access token con el refresh token guardado
async function tryRefreshToken() {
  const refresh = getRefreshToken()
  if (!refresh) return false

  try {
    const res = await fetch(`${BASE_URL}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!res.ok) return false
    const data = await res.json()
    accessToken = data.access_token // Actualizar el access token en memoria
    return true
  } catch {
    return false
  }
}

// ── AUTH ───────────────────────────────────────────────────────────────────────

export const auth = {
  // POST /auth/register — Registrar nuevo usuario
  register: (email, password, nombre, rol) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, nombre, rol }),
    }),

  // POST /auth/login — Iniciar sesión
  login: (email, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  // POST /auth/logout — Cerrar sesión (revoca el refresh token)
  logout: () => {
    const refresh = getRefreshToken()
    return request('/auth/logout', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: refresh }),
    })
  },
}

// ── USUARIOS / PERFIL ──────────────────────────────────────────────────────────

export const users = {
  // GET /users/me — Obtener mi perfil
  getMe: () => request('/users/me'),

  // PUT /users/me — Actualizar perfil (solo los campos enviados)
  updateMe: (fields) =>
    request('/users/me', {
      method: 'PUT',
      body: JSON.stringify(fields),
    }),

  // POST /users/me/change-password — Cambiar contraseña
  changePassword: (password_actual, password_nuevo) =>
    request('/users/me/change-password', {
      method: 'POST',
      body: JSON.stringify({ password_actual, password_nuevo }),
    }),
}

// ── NUTRICIÓN ──────────────────────────────────────────────────────────────────

export const nutrition = {
  // POST /nutrition/food — Registrar alimento
  logFood: (data) =>
    request('/nutrition/food', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // GET /nutrition/food/today — Comidas de hoy
  getToday: () => request('/nutrition/food/today'),

  // GET /nutrition/food?fecha=YYYY-MM-DD — Comidas de una fecha
  getByDate: (fecha) => request(`/nutrition/food?fecha=${fecha}`),

  // PUT /nutrition/food/:id — Editar cantidad
  updateFood: (id, cantidad_g) =>
    request(`/nutrition/food/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ cantidad_g }),
    }),

  // DELETE /nutrition/food/:id — Eliminar alimento
  deleteFood: (id) =>
    request(`/nutrition/food/${id}`, { method: 'DELETE' }),

  // GET /nutrition/history?dias=7 — Historial calórico
  getHistory: (dias = 7) => request(`/nutrition/history?dias=${dias}`),
}

// ── EJERCICIO ──────────────────────────────────────────────────────────────────

export const exercise = {
  // POST /exercise/ — Registrar ejercicio
  logExercise: (data) =>
    request('/exercise/', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // GET /exercise/today — Ejercicios de hoy
  getToday: () => request('/exercise/today'),

  // GET /exercise/?fecha=YYYY-MM-DD — Ejercicios de una fecha
  getByDate: (fecha) => request(`/exercise/?fecha=${fecha}`),

  // DELETE /exercise/:id — Eliminar ejercicio
  deleteExercise: (id) =>
    request(`/exercise/${id}`, { method: 'DELETE' }),
}

// ── PESO ───────────────────────────────────────────────────────────────────────

export const weight = {
  // POST /weight/ — Registrar peso
  logWeight: (peso_kg) =>
    request('/weight/', {
      method: 'POST',
      body: JSON.stringify({ peso_kg }),
    }),

  // GET /weight/history?dias=30 — Historial de peso
  getHistory: (dias = 30) => request(`/weight/history?dias=${dias}`),
}

// ── DASHBOARD ──────────────────────────────────────────────────────────────────

export const dashboard = {
  // GET /dashboard/ — Resumen del día
  get: () => request('/dashboard/'),
}

// ── PLANES ─────────────────────────────────────────────────────────────────────

export const plans = {
  // GET /plans/active/:tipo — Plan activo
  getActive: (tipo) => request(`/plans/active/${tipo}`),

  // GET /plans/ — Todos los planes
  getAll: () => request('/plans/'),

  // POST /plans/ — Crear plan
  create: (tipo, titulo, contenido) =>
    request('/plans/', {
      method: 'POST',
      body: JSON.stringify({ tipo, titulo, contenido }),
    }),
}

// ── ENTRENADOR ─────────────────────────────────────────────────────────────────

export const trainer = {
  // POST /trainer/invite — Generar código de invitación
  createInvite: () =>
    request('/trainer/invite', { method: 'POST' }),

  // POST /trainer/join — Usuario se une a entrenador
  joinTrainer: (codigo) =>
    request('/trainer/join', {
      method: 'POST',
      body: JSON.stringify({ codigo }),
    }),

  // GET /trainer/clients — Lista de clientes
  getClients: () => request('/trainer/clients'),

  // GET /trainer/clients/:id — Detalle de un cliente
  getClientDetail: (id) => request(`/trainer/clients/${id}`),

  // GET /trainer/clients/:id/nutrition — Nutrición de un cliente
  getClientNutrition: (id, fecha) =>
    request(`/trainer/clients/${id}/nutrition${fecha ? `?fecha=${fecha}` : ''}`),

  // GET /trainer/clients/:id/exercise — Ejercicios de un cliente
  getClientExercise: (id, fecha) =>
    request(`/trainer/clients/${id}/exercise${fecha ? `?fecha=${fecha}` : ''}`),

  // POST /trainer/clients/:id/plans — Asignar plan a cliente
  assignPlan: (clientId, tipo, titulo, contenido) =>
    request(`/trainer/clients/${clientId}/plans`, {
      method: 'POST',
      body: JSON.stringify({ client_id: clientId, tipo, titulo, contenido }),
    }),

  // DELETE /trainer/clients/:id — Desvincular cliente
  unlinkClient: (id) =>
    request(`/trainer/clients/${id}`, { method: 'DELETE' }),
}

// ── CHAT IA ────────────────────────────────────────────────────────────────────

export const chat = {
  // POST /chat — Enviar mensaje al agente IA
  // session_id = null para nueva conversación, UUID para continuar
  sendMessage: (message, session_id = null) =>
    request('/chat', {
      method: 'POST',
      body: JSON.stringify({ message, session_id }),
    }),

    // POST /chat/voice — Enviar un audio grabado, recibe transcripción + respuesta de la IA
  // audioBlob = Blob del audio grabado con MediaRecorder
  sendVoiceMessage: (audioBlob, session_id = null) => {
    const formData = new FormData()
    formData.append('audio', audioBlob, 'grabacion.webm')
    if (session_id) formData.append('session_id', session_id)
    return requestAudio('/chat/voice', formData)
  },

  // GET /chat/sessions — Historial de conversaciones
  getSessions: () => request('/chat/sessions'),

  // DELETE /chat/sessions/:id — Eliminar conversación
  deleteSession: (id) =>
    request(`/chat/sessions/${id}`, { method: 'DELETE' }),
}


// ── Función base para requests con AUDIO (multipart/form-data) ────────────────
// No puede usar request() normal porque ese fuerza 'Content-Type: application/json'.
// Con FormData el navegador pone el Content-Type correcto solo (con el boundary).
async function requestAudio(path, formData, retry = true) {
  const headers = {}
  if (accessToken) {
    headers['Authorization'] = `Bearer ${accessToken}`
  }

  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers,        // SIN Content-Type — el navegador lo pone solo para FormData
    body: formData,
  })

  // Mismo manejo de 401 que el request() normal
  if (res.status === 401 && retry) {
    const refreshed = await tryRefreshToken()
    if (refreshed) {
      return requestAudio(path, formData, false)
    } else {
      clearTokens()
      window.dispatchEvent(new Event('auth:logout'))
      throw new Error('Sesión expirada. Inicia sesión de nuevo.')
    }
  }

  const data = await res.json()

  if (!res.ok) {
    const msg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    throw new Error(msg || `Error ${res.status}`)
  }

  return data
}