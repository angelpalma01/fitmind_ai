/** @type {import('tailwindcss').Config} */
export default {
  // Escanea todos los archivos JS/JSX para purgar CSS no usado en producción
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      // Paleta de colores FitMind
      colors: {
        brand: {
          50:  '#f0fdf4',
          100: '#dcfce7',
          400: '#4ade80',
          500: '#22c55e', // Verde principal FitMind
          600: '#16a34a',
          700: '#15803d',
          900: '#14532d',
        },
        dark: {
          800: '#1a1a2e', // Fondo sidebar
          900: '#0f0f1a', // Fondo más oscuro
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
