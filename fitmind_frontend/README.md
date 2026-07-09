# FitMind Frontend

Interfaz web del ecosistema FitMind construida con **React + Vite + Tailwind CSS**.

## Stack técnico
- **Node.js** — runtime de JavaScript
- **React 18** — librería de UI con hooks y Context API
- **Vite 5** — bundler ultrarrápido con HMR
- **JavaScript (ES Modules)** — sin TypeScript para simplicidad
- **Tailwind CSS 3** — utilidades CSS sin configuración manual
- **React Router v6** — enrutamiento del lado del cliente (SPA)
- **Recharts** — gráficas de peso y calorías
- **Lucide React** — iconos SVG

---

## Instalación y arranque

### Requisitos previos
- Node.js 18 o superior
- La API FitMind corriendo en `http://localhost:8000`
- El servicio de IA corriendo en `http://localhost:8001`

### Pasos

```bash
# 1. Instalar dependencias
npm install

# 2. Arrancar en modo desarrollo
npm run dev

# 3. Abrir en el navegador
# http://localhost:5173
```

### Build para producción
```bash
npm run build
npm run preview  # Vista previa del build
```

---

## Estructura del proyecto

```
src/
├── main.jsx                  # Punto de entrada de React
├── App.jsx                   # Enrutador principal con guards de auth
├── index.css                 # Tailwind + estilos globales
│
├── services/
│   └── api.js                # Cliente HTTP central — todas las llamadas a la API
│
├── context/
│   └── AuthContext.jsx       # Estado global de autenticación (JWT, perfil, logout)
│
├── components/
│   └── AppLayout.jsx         # Sidebar + Outlet para páginas privadas
│
└── pages/
    ├── LoginPage.jsx         # Inicio de sesión
    ├── RegisterPage.jsx      # Registro con selección de rol
    ├── DashboardPage.jsx     # Pantalla principal (métricas del día)
    ├── NutritionPage.jsx     # Registro y consulta de comidas
    ├── ExercisePage.jsx      # Registro y consulta de ejercicios
    ├── ProgressPage.jsx      # Gráficas de peso y calorías (Recharts)
    ├── ChatPage.jsx          # Chat con el agente FitMind IA
    ├── ProfilePage.jsx       # Editar perfil y condiciones médicas
    └── TrainerPage.jsx       # Panel del entrenador (B2B)
```

---

## Rutas de la aplicación

| Ruta         | Página              | Rol requerido |
|--------------|---------------------|---------------|
| `/login`     | Inicio de sesión    | Público       |
| `/register`  | Registro            | Público       |
| `/dashboard` | Dashboard           | usuario       |
| `/nutrition` | Nutrición           | usuario       |
| `/exercise`  | Ejercicio           | usuario       |
| `/progress`  | Progreso            | usuario       |
| `/chat`      | Chat con IA         | usuario       |
| `/profile`   | Perfil              | usuario       |
| `/trainer`   | Panel entrenador    | entrenador    |

---

## Proxy de Vite (evita CORS en desarrollo)

Todas las llamadas a `/api/...` se redirigen automáticamente a `http://localhost:8000`:

```js
// vite.config.js
proxy: {
  '/api': {
    target: 'http://localhost:8000',
    rewrite: (path) => path.replace(/^\/api/, '')
  }
}
```

El frontend llama a `/api/auth/login` → Vite lo convierte en `http://localhost:8000/auth/login`.

---

## Variables de entorno (opcional)

Si quieres cambiar la URL de la API en producción, crea un `.env.local`:

```bash
VITE_API_URL=https://api.fitmind.app
```

Y actualiza `BASE_URL` en `src/services/api.js`.
