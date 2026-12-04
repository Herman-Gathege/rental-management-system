import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vitest configuration (Sprint 7.5 automated tests).
// jsdom gives the component tests a DOM; the setup file wires jest-dom matchers.
export default defineConfig({
  plugins: [react()],
  esbuild: {
    jsx: 'automatic',
    jsxImportSource: 'react',
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.js'],
    css: false,
    include: ['src/**/*.{test,spec}.{js,jsx}'],
  },
})