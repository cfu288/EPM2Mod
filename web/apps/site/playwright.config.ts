import { defineConfig, devices } from '@playwright/test'

// End-to-end checks in a real browser (drag and drop cannot be tested in jsdom), against the production build.
// E2E_BROWSERS names the engines, separated by commas (chromium, firefox, webkit); CI runs Chromium only.
const ENGINES = { chromium: 'Desktop Chrome', firefox: 'Desktop Firefox', webkit: 'Desktop Safari' } as const
const engines = (process.env.E2E_BROWSERS ?? 'chromium').split(',') as (keyof typeof ENGINES)[]
export default defineConfig({
  testDir: './e2e',
  forbidOnly: !!process.env.CI,
  // each test by name, so a CI log shows which tests ran and which were skipped
  reporter: 'list',
  use: { baseURL: 'http://localhost:4319/EPM2Mod/' },
  projects: engines.map((name) => ({ name, use: { ...devices[ENGINES[name]] } })),
  webServer: { command: 'npx vite preview --port 4319 --strictPort', url: 'http://localhost:4319/EPM2Mod/' },
})
