/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0A1120", panel: "#0F1A2E", panel2: "#14223A", line: "#1F2F4A",
        ink: "#E8EEF8", mute: "#8EA0BB", dim: "#5F7391",
        forecast: "#38BDF8", actual: "#F5B84B", good: "#34D399", bad: "#F87171", base: "#7C8DA6", violet: "#A78BFA",
      },
      fontFamily: { sans: ["Manrope", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
