/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#174C43",
          dark: "#103730",
          teal: "#397C70",
          sage: "#E8F0EB",
          surface: "#F7F8F6",
          ink: "#202B29",
          muted: "#74817C",
          border: "#E1E6E2",
        },
        danger: {
          DEFAULT: "#B42318",
          soft: "#FEF3F2",
          border: "#FECDCA",
        },
        warning: {
          DEFAULT: "#B54708",
          soft: "#FFFAEB",
          border: "#FEDF89",
        },
      },
      fontFamily: {
        sans: ["Inter", "Manrope", "system-ui", "-apple-system", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(23, 76, 67, 0.04), 0 4px 16px rgba(23, 76, 67, 0.04)",
        lift: "0 8px 28px rgba(23, 76, 67, 0.09)",
      },
    },
  },
  plugins: [],
};
