/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        burnt: '#D9641E',
        flame: '#ED7D27',
        sand: '#ECE2D2',
        canvas: '#F7F7F7',
        graphite: '#41423A',
        ink: '#141414',
        line: '#DCDAD3',
      },
      fontFamily: {
        display: ['Archivo', 'Helvetica Neue', 'Arial', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
