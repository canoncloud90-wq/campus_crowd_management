/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#04070C",
        navy: { DEFAULT: "#0C1726", 2: "#112033", rule: "#1B2B42" },
        cyan: { live: "#2FD5EA", dim: "#1A8FA0" },
        text: { DEFAULT: "#D5E0EC", muted: "#7C8DA3" },
        warn: "#F2A93B",
        crit: "#EF5A5F",
        ok: "#4FD18B",
      },
      fontFamily: {
        sans: ["Barlow", "system-ui", "sans-serif"],
        display: ["'Barlow Condensed'", "Barlow", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
