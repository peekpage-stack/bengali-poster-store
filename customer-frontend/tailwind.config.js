/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      screens: {
        xs: "420px",
        "3xl": "1920px",
      },
      spacing: {
        "0.2": "0.05rem",
        "18": "4.5rem",
        "22": "5.5rem",
        "26": "6.5rem",
      },
      opacity: {
        "8": "0.08",
        "12": "0.12",
        "98": "0.98",
      },
      colors: {
        // Primary Terracotta / Burnt Sienna Palette (slightly deepened for WCAG AA contrast)
        primary: {
          DEFAULT: "#ad5119",
          hover: "#8b3d10",
          container: "#d9773f",
          fixed: "#fae3cf",
          "fixed-dim": "#eb9c68",
          dark: "#77350e",
          light: "#fdf1e6",
        },
        // Secondary Charcoal Warm Slate (crisper muted copy)
        secondary: {
          DEFAULT: "#5f564f",
          container: "#e5dcd2",
          fixed: "#e5dcd2",
          "fixed-dim": "#c5bbb1",
          dark: "#423a33",
          light: "#f4efe8",
        },
        // Tertiary Crimson / Rose Heritage Pigment
        tertiary: {
          DEFAULT: "#7a2e2e",
          container: "#c96262",
          fixed: "#fadcdc",
          "fixed-dim": "#e39494",
          dark: "#5d2222",
        },
        // Surface & Background Tones (Archival Museum Paper preserved)
        surface: {
          DEFAULT: "#faf5ee",
          bright: "#faf5ee",
          dim: "#d6cec3",
          variant: "#e8e0d4",
          tint: "#ad5119",
          container: {
            lowest: "#ffffff",
            low: "#f5eee5",
            DEFAULT: "#f0e8de",
            high: "#e7dfd3",
            highest: "#ded5c8",
          },
        },
        background: "#faf5ee",
        "on-surface": "#261e1a",
        "on-surface-variant": "#4e453e",
        "on-background": "#261e1a",
        "on-primary": "#ffffff",
        "on-secondary": "#ffffff",
        "on-tertiary": "#ffffff",
        "inverse-surface": "#261e1a",
        "inverse-on-surface": "#faf5ee",

        // Outlines & Borders (stronger card & input definition)
        outline: "#857a71",
        "outline-variant": "#c9bfb4",
        border: "#dbd2c6",
        "border-subtle": "#e7dfd3",

        // Accent Colors
        gold: {
          DEFAULT: "#b99546",
          light: "#faf5eb",
          dark: "#836522",
        },
        vermilion: "#d62828",
        ink: "#111111",
        canvas: "#faf5ee",
        error: {
          DEFAULT: "#c0392b",
          container: "#fce4e0",
        },
      },
      fontFamily: {
        headline: ["'EB Garamond'", "Georgia", "serif"],
        display: ["'Playfair Display'", "'EB Garamond'", "Georgia", "serif"],
        body: ["'Manrope'", "'Plus Jakarta Sans'", "sans-serif"],
        sans: ["'Manrope'", "'Plus Jakarta Sans'", "sans-serif"],
        label: ["'Manrope'", "'Plus Jakarta Sans'", "sans-serif"],
        bengali: ["'Noto Serif Bengali'", "serif"],
      },
      borderRadius: {
        DEFAULT: "0.25rem",
        sm: "0.125rem",
        md: "0.375rem",
        lg: "0.5rem",
        xl: "0.75rem",
        "2xl": "1rem",
        full: "9999px",
      },
      boxShadow: {
        xs: "0 1px 2px 0 rgba(58, 48, 42, 0.06)",
        atelier: "0 20px 45px -15px rgba(24, 20, 15, 0.1), 0 0 1px 1px rgba(24, 20, 15, 0.05)",
        subtle: "0 4px 20px -2px rgba(24, 20, 15, 0.05)",
        float: "0 30px 60px -20px rgba(194, 101, 42, 0.14)",
        frame: "0 22px 48px -12px rgba(17, 17, 17, 0.24), 0 0 0 1px rgba(17, 17, 17, 0.08)",
        gallery: "0 24px 50px -18px rgba(58, 48, 42, 0.28), 0 6px 14px -6px rgba(58, 48, 42, 0.14)",
        glass: "0 8px 32px 0 rgba(58, 48, 42, 0.08)",
        nav: "0 1px 8px rgba(58, 48, 42, 0.04)",
        "nav-scrolled": "0 8px 28px -12px rgba(58, 48, 42, 0.14)",
      },
      backdropBlur: {
        xs: "2px",
      },
    },
  },
  plugins: [],
};
