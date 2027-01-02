import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { firstReleasePlugin } from './firstRelease'
import { releasedFirmware } from '@epm2mod/ui/releasedFirmware'
import { docsPlugin, ROOT } from './docs'

// The public site. GitHub Pages serves it under /<repository>/
export default defineConfig({
  base: '/EPM2Mod/',
  plugins: [react(), tailwindcss(), releasedFirmware(), firstReleasePlugin(), docsPlugin()],
  // so the Docs pages can show pictures from docs/, let the dev server read the whole repository
  server: { fs: { allow: [ROOT] } },
  // the preview pictures stay files (the tests and the browser cache name them)
  build: { assetsInlineLimit: 0 },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['@epm2mod/ui/test/setup'],
    include: ['src/**/*.test.{ts,tsx}', 'docs.test.ts'],
  },
})
