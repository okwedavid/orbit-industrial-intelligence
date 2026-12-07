import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        graphite: "#151B1D",
        charcoal: "#20292B",
        panel: "#232E30",
        panel2: "#1B2426",
        edge: "#31403F",
        teal: { DEFAULT: "#19B7A5", dim: "#0F8578", bright: "#2BD9C4" },
        lime: { DEFAULT: "#B7D84B", dim: "#8FA63A" },
        warm: "#F4F4EE",
        amber: { DEFAULT: "#E5A93D", dim: "#B5822A" },
        coral: { DEFAULT: "#E46D56", dim: "#B8523F" },
        slate: { orbit: "#718083" },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        card: "0 1px 0 0 rgba(255,255,255,0.04) inset, 0 8px 24px -12px rgba(0,0,0,0.5)",
      },
    },
  },
  plugins: [],
};
export default config;
