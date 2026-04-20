/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        clinical: {
          bg: '#f1f5f9',
          panel: '#ffffff',
          accent: '#0f766e',
          muted: '#64748b'
        }
      }
    }
  },
  plugins: []
}
