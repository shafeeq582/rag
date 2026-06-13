/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: {
          base: "#0F0F11",
          surface: "#1A1A1F",
          elevated: "#222228",
          border: "#2A2A32",
        },
        accent: {
          DEFAULT: "#6366F1",
          hover: "#818CF8",
          muted: "#3730A3",
        },
        text: {
          primary: "#F1F5F9",
          secondary: "#94A3B8",
          muted: "#475569",
        },
        status: {
          success: "#22C55E",
          error: "#EF4444",
          warning: "#F59E0B",
          info: "#38BDF8",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "Fira Code", "monospace"],
      },
      animation: {
        "pulse-slow": "pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        "glow": "glow 2s ease-in-out infinite alternate",
      },
      keyframes: {
        glow: {
          from: { boxShadow: "0 0 5px #6366F1, 0 0 10px #6366F1" },
          to: { boxShadow: "0 0 10px #6366F1, 0 0 20px #6366F1, 0 0 30px #6366F1" },
        },
      },
    },
  },
  plugins: [],
};
