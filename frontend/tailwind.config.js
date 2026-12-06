/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 900: "#05070d", 800: "#0a0f1c", 700: "#0f1626", 600: "#161f33" },
        accent: { DEFAULT: "#22d3ee", soft: "#67e8f9", deep: "#0891b2" },
        warn: { DEFAULT: "#f59e0b", soft: "#fbbf24" },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "monospace"],
      },
      boxShadow: {
        glow: "0 0 24px -4px rgba(34,211,238,0.45)",
        "glow-amber": "0 0 24px -4px rgba(245,158,11,0.45)",
      },
    },
  },
  plugins: [],
};
