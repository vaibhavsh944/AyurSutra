/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
    "../packages/shared-i18n/src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ayur: {
          primary: "#1b4d3e",     // Herbal forest green
          secondary: "#8fbc8f",   // Soft sage
          accent: "#c17f59",      // Warm terracotta
          dark: "#122a21",        // Deep evergreen
          light: "#f7f9f6",       // Natural background
        },
      },
    },
  },
  plugins: [],
}
