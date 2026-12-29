/** Deep green with a marigold accent; greys carry a little of the same green. */
const green = {
  50: "#eef7f4",
  100: "#d8eee6",
  200: "#b2dccf",
  300: "#7fc3b0",
  400: "#46a38b",
  500: "#1c856d",
  600: "#0f6f5a",
  700: "#0b5d4b",
  800: "#0a4b3d",
  900: "#0a3b31",
  950: "#062620",
};

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        brand: green,
        // The pages use Tailwind's own names; both point at the same palette.
        emerald: green,
        slate: {
          50: "#f6f9f8",
          100: "#edf2f0",
          200: "#dfe7e4",
          300: "#c4d0cb",
          400: "#84958e",
          500: "#5b6d66",
          600: "#465850",
          700: "#33433c",
          800: "#21302a",
          900: "#12211b",
          950: "#0a1511",
        },
        marigold: { 100: "#fdf0cf", 300: "#fad17a", 400: "#f5b93f", 500: "#e39d17", 800: "#7a4b06" },
      },
      // Bangla letters need more room than Tailwind's default small sizes give.
      fontSize: {
        xs: ["0.8125rem", { lineHeight: "1.3rem" }],
        sm: ["0.9rem", { lineHeight: "1.5rem" }],
      },
      spacing: { 4.5: "1.125rem" },
      boxShadow: {
        xs: "0 1px 2px 0 rgb(10 59 49 / 0.05)",
        sm: "0 1px 2px 0 rgb(10 59 49 / 0.05), 0 1px 8px 0 rgb(10 59 49 / 0.03)",
      },
      borderRadius: { xs: "0.125rem" },
      fontFamily: {
        sans: ["Noto Sans Bengali", "Noto Sans", "sans-serif"],
      },
    },
  },
  plugins: [],
};
