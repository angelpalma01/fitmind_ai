// Punto de entrada de React
// React 18: usa createRoot en lugar del antiguo ReactDOM.render
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import './index.css' // Estilos globales + directivas Tailwind

// Monta la app en el div#root del index.html
ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    {/* StrictMode: en desarrollo detecta problemas y double-renders para testing */}
    <App />
  </React.StrictMode>
)
