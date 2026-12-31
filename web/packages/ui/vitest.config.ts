import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import { releasedFirmware } from './releasedFirmware'

export default defineConfig({
  plugins: [react(), releasedFirmware()],
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
  },
})
