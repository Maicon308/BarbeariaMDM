/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        barber: {
          ink: "#11110f",
          panel: "#191916",
          gold: "#c69b5a",
          "gold-light": "#dfbd83",
        },
      },
    },
  },
  plugins: [],
};
