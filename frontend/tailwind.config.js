import { fileURLToPath } from 'node:url';

const rootDir = fileURLToPath(new URL('.', import.meta.url)).replace(/\\/g, '/');

/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [`${rootDir}index.html`, `${rootDir}src/**/*.{ts,tsx,js,jsx}`],
  theme: {
    extend: {
      colors: {
        canvas: '#0B0E14',
        surface: '#131720',
        'surface-hover': '#181E2A',
        hairline: '#1F2633',
        'ink-primary': '#F3F4F6',
        'ink-secondary': '#8B949E',
        'ink-muted': '#64748B',
        'signal-long': '#10B981',
        'signal-danger': '#EF4444',
        'signal-amber': '#F59E0B',
        'signal-engine': '#38BDF8',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        display: ['Public Sans', 'Inter', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
};
