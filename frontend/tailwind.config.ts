import type { Config } from "tailwindcss";

// Shared design-system tokens for the whole frontend (spec: "shared design
// system for the whole frontend, before touching any individual pages").
// Every page/component should pull colors, spacing and type sizes from
// here instead of one-off hex codes, so the whole app stays visually
// consistent. Palette: purple/lilac/light-blue, per the brand's requested
// color feel (chosen to match that feel, not pixel-sampled from the logo).
const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          50: "#F5F3FE",
          100: "#EDE9FE",
          200: "#DDD3FC",
          300: "#C3AEFA",
          400: "#A480F5",
          500: "#8B5CF6",
          600: "#7C3AED",
          700: "#6D28D9",
          800: "#5B21B6",
          900: "#3E1A73",
          DEFAULT: "#7C3AED",
        },
        // Convenience aliases requested explicitly (primary / primary-light
        // / accent) - same colors as the scale above, just easier to reach
        // for in class names like `bg-primary-light` or `text-primary-dark`.
        "primary-light": "#EDE9FE",
        "primary-dark": "#5B21B6",
        accent: {
          50: "#EFF8FF",
          100: "#DCEEFF",
          200: "#BCE0FF",
          300: "#8FCBFF",
          400: "#5CB1FC",
          500: "#3B9CF0",
          600: "#2680D9",
          DEFAULT: "#3B9CF0",
        },
        "accent-light": "#DCEEFF",
        "accent-dark": "#2680D9",

        // Neutral surfaces - very slightly purple-tinted rather than pure
        // gray, so cards/backgrounds feel like part of the same palette.
        background: "#F7F6FC",
        surface: "#FFFFFF",
        border: "#E7E3F5",

        // Text scale (named "ink" to avoid clashing with Tailwind's own
        // `text-*` size utilities).
        ink: {
          900: "#1F1B33",
          700: "#463F5C",
          500: "#78708F",
          300: "#B4AEC9",
        },

        // Semantic status colors - used for KPI up/down trends, badges,
        // form errors, etc. Deliberately outside the purple family so
        // success/danger states stay instantly recognizable.
        success: "#16A34A",
        warning: "#D97706",
        danger: "#DC2626",
      },
      fontFamily: {
        // IRANSans first (registered in globals.css, five real weights
        // from /fonts/), falling back to system fonts that still render
        // Persian reasonably well in the rare case the font fails to load.
        sans: ["IRANSans", "Tahoma", "Segoe UI", "Arial", "sans-serif"],
      },
      fontSize: {
        // Small, consistent type scale, per spec: heading sizes, body
        // text, small/caption text.
        display: ["2.25rem", { lineHeight: "2.75rem", fontWeight: "700" }],
        "heading-1": ["1.875rem", { lineHeight: "2.375rem", fontWeight: "700" }],
        "heading-2": ["1.5rem", { lineHeight: "2rem", fontWeight: "700" }],
        "heading-3": ["1.25rem", { lineHeight: "1.75rem", fontWeight: "600" }],
        body: ["0.9375rem", { lineHeight: "1.625rem", fontWeight: "400" }],
        "body-sm": ["0.8125rem", { lineHeight: "1.375rem", fontWeight: "400" }],
        caption: ["0.75rem", { lineHeight: "1.125rem", fontWeight: "500" }],
      },
      boxShadow: {
        // Soft, purple-tinted shadow used on cards/buttons instead of a
        // plain gray one, matching the "soft shadows" look in the
        // reference screenshots.
        card: "0 2px 8px -2px rgba(124, 58, 237, 0.08), 0 12px 24px -12px rgba(124, 58, 237, 0.12)",
        "card-hover": "0 4px 12px -2px rgba(124, 58, 237, 0.12), 0 16px 32px -12px rgba(124, 58, 237, 0.18)",
      },
      borderRadius: {
        "2xl": "1rem",
        "3xl": "1.5rem",
      },
    },
  },
  plugins: [],
};

export default config;
