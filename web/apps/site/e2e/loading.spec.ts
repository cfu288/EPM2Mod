import { expect, test, type Page } from '@playwright/test'

/** Hold every request for a file whose name matches, until the returned function is called. */
async function hold(page: Page, name: RegExp) {
  let release: () => void = () => undefined
  const held = new Promise<void>((resolve) => (release = resolve))
  await page.route(name, async (route) => {
    await held
    await route.continue()
  })
  return release
}

const menu = (page: Page, name: string) => page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name })
const heading = (page: Page, name: string) => page.getByRole('heading', { level: 1, name, exact: true })

test('a slow page keeps the old one, then shows the loading drawing until it is ready', async ({ page }) => {
  const release = await hold(page, /\/assets\/Install-/)
  await page.goto('./features')
  await menu(page, 'Install').click()
  await expect(menu(page, 'Install')).toHaveAttribute('aria-current', 'page')
  await expect(heading(page, 'Features')).toBeVisible()
  await expect(page.getByRole('status')).toBeVisible()
  await expect(heading(page, 'Features')).toBeHidden()
  await page.waitForTimeout(700)
  await page.screenshot({ path: 'test-results/loading.png' })
  release()
  await expect(heading(page, 'Install')).toBeVisible()
  await expect(page.getByRole('status')).toHaveCount(0)
  await expect(page).toHaveTitle('Install · EPM2Mod')
})

test('the Docs list needs no file of its own, and Install downloads before its click', async ({ page }) => {
  const loaded: string[] = []
  page.on('request', (request) => loaded.push(request.url()))
  await page.goto('./')
  await expect.poll(() => loaded.some((url) => url.includes('/assets/Install-'))).toBe(true)
  loaded.length = 0
  await menu(page, 'Docs').click()
  await expect(heading(page, 'Docs')).toBeVisible()
  expect(loaded).toEqual([])
})

test('pointing at a guide downloads it, and its click shows it with no loading drawing', async ({ page }) => {
  await page.goto('./docs')
  const link = page.getByRole('link', { name: 'Webcam', exact: true })
  const guide = page.waitForResponse(/\/assets\/webcam-/)
  await link.hover()
  await guide
  await link.click()
  await expect(heading(page, 'Webcam')).toBeVisible()
  await expect(page).toHaveTitle('Webcam · EPM2Mod')
  await expect(page.getByRole('status')).toHaveCount(0)
})

test('a page whose file does not arrive says so', async ({ page }) => {
  await page.route(/\/assets\/webcam-/, (route) => route.abort())
  await page.goto('./docs/guide/webcam')
  await expect(page.getByRole('alert')).toContainText("This page didn't load")
  await expect(page.getByRole('button', { name: 'Reload' })).toBeVisible()
})
