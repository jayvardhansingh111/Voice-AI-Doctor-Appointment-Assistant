/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#0A2342',        // deep navy: text and the call panel
        cobalt: { DEFAULT: '#1556D6', dark: '#0E3FA3', soft: '#E3EDFC' },
        mist: '#F3F7FD',       // page wash
        line: '#DCE6F5',       // hairlines
        slate2: '#5B6B86',     // secondary text
        signal: '#1F9D6B',     // "call" green
        alert: '#C0392B',
      },
      fontFamily: {
        display: ['Fraunces', 'Georgia', 'serif'],
        sans: ['"DM Sans"', 'system-ui', 'sans-serif'],
      },
      keyframes: {
        ring: { '0%': { transform: 'scale(1)', opacity: '.55' }, '100%': { transform: 'scale(1.7)', opacity: '0' } },
        toastIn: { from: { transform: 'translateX(16px)', opacity: '0' }, to: { transform: 'none', opacity: '1' } },
        flash: { '0%': { backgroundColor: '#CFE0FF' }, '100%': { backgroundColor: 'transparent' } },
        dots: { '0%,80%,100%': { opacity: '.25' }, '40%': { opacity: '1' } },
      },
      animation: {
        ring: 'ring 1.6s ease-out infinite',
        toast: 'toastIn .25s ease-out',
        flash: 'flash 2.4s ease-out',
        dots: 'dots 1.2s infinite',
      },
    },
  },
  plugins: [],
}
