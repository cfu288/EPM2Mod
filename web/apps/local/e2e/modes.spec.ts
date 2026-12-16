import { expect, test, type Page } from '@playwright/test'

// The app's modes from launch (experiments/2026-12-16-app-modes/DESIGN.md): the chooser, firmware mode and webcam
// mode, at 1280 and 390 px, with a screenshot of each state for the contact sheet.

const APPS = /Zoom|\bMeet\b|FaceTime|OBS|Teams|Skype|Webex/
// A one-pixel JPEG stands in for the camera's picture.
const JPEG = Buffer.from(
  '/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=',
  'base64',
)
const CARD = { path: '/Volumes/CARD', name: 'CARD', size: 32e9, free: 31e9, label: 'CARD' }
const JOB = {
  job: 1,
  firmware: 'original',
  lines: [],
  step: 1,
  steps: 2,
  done: false,
  error: null,
  sha256: null,
  card: CARD.path,
  files: [],
  camera_steps: [{ id: 'eject', text: 'Eject the card and take it out.' }],
  slots: [],
}

/** The calls of `epm2mod serve`; `webcam: null` is a server with no webcam (not the Mac app). */
async function fakeServer(page: Page, opts: { webcam?: object | null; device?: string; jobDone?: boolean } = {}) {
  const job = { value: null as object | null }
  await page.route('/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/build') return route.fulfill({ json: { name: 'b', what: 'w', sha256: null } })
    if (path === '/api/cards') return route.fulfill({ json: [CARD] })
    if (path === '/api/job') return route.fulfill({ json: job.value })
    if (path === '/api/tether') return route.fulfill({ json: { status: 'idle', folder: '', available: true } })
    if (path === '/api/make') {
      const { firmware } = route.request().postDataJSON() as { firmware: string }
      job.value = { ...JOB, firmware, done: opts.jobDone === true, step: opts.jobDone === true ? 2 : 1 }
      return route.fulfill({ json: job.value })
    }
    if (path === '/api/webcam' && opts.webcam !== null)
      return route.fulfill({
        json: {
          status: 'idle',
          error: '',
          fps: 0,
          width: 1920,
          address: 'http://127.0.0.1:8484',
          firmware: { need: '2026.12.20', installer: true },
          ...opts.webcam,
        },
      })
    if (path === '/api/camera-device' && opts.device)
      return route.fulfill({ json: { status: opts.device, error: '', macos: 15 } })
    if (path === '/api/ping') return route.fulfill({ json: { ok: true } })
    return route.fulfill({ status: 404, json: { error: 'no such call' } })
  })
  await page.route('/webcam/stream.mjpg*', (route) => route.fulfill({ contentType: 'image/jpeg', body: JPEG }))
}

async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0)
  await page.waitForTimeout(300)
  await page.screenshot({ path: `test-results/modes/${name}.png`, fullPage: true })
}

/** C6 and C13: no app names anywhere, and the header fits the width. */
async function common(page: Page) {
  await expect(page.locator('body')).not.toContainText(APPS)
  const fits = await page.evaluate<boolean>(
    "document.querySelector('header').scrollWidth <= document.querySelector('header').clientWidth && document.documentElement.scrollWidth <= window.innerWidth",
  )
  expect(fits).toBe(true)
}

for (const width of [1280, 390]) {
  test.describe(`at ${String(width)} px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
    })

    test('C1: the chooser, then firmware mode, and the switch both ways', async ({ page }) => {
      await fakeServer(page, { device: 'off' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('heading', { name: 'What do you want to do?' })).toBeVisible()
      await expect(page).toHaveTitle('EPM2Mod')
      await expect(page.locator('main button')).toHaveCount(2)
      await expect(page.getByRole('button', { name: /^Switch to/ })).toHaveCount(0)
      await common(page)
      await shot(page, `${String(width)}-01-chooser`)

      await page.getByRole('button', { name: /^Install or update firmware/ }).click()
      await expect(page.getByRole('heading', { name: 'Where to put the files' })).toBeFocused()
      await expect(page).toHaveTitle('EPM2Mod Firmware')
      await expect(page.locator('header')).toContainText('Firmware')
      await expect(page.locator('main')).not.toContainText(/webcam/i)
      await common(page)
      await shot(page, `${String(width)}-04-firmware-start`)

      await page.getByRole('button', { name: 'Next' }).click()
      await expect(page.getByRole('heading', { name: 'Choose what to install' })).toBeVisible()
      await page.getByRole('button', { name: 'Switch to Webcam' }).click()
      await expect(page.getByRole('heading', { name: 'Webcam' })).toBeFocused()
      await expect(page).toHaveTitle('EPM2Mod Webcam')
      await expect(page.locator('body')).not.toContainText(/installer/i)
      await common(page)
      await shot(page, `${String(width)}-07-webcam-turn-on`)

      // C10: back to the installer's step the user left
      await page.getByRole('button', { name: 'Switch to Firmware' }).click()
      await expect(page.getByRole('heading', { name: 'Choose what to install' })).toBeVisible()
      await shot(page, `${String(width)}-05-firmware-step`)
    })

    test('C2: the suggested webcam, set up and live', async ({ page }) => {
      await fakeServer(page, { device: 'on' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('button', { name: /^Use as a webcam/ })).toContainText('Set up on this Mac')
      await shot(page, `${String(width)}-02-chooser-set-up`)
    })

    test('C2, C9: a live session is suggested, and locks the switch', async ({ page }) => {
      await fakeServer(page, { device: 'on', webcam: { status: 'streaming', fps: 29.9, calls: 1 } })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('button', { name: /^Use as a webcam/ })).toContainText('Live now')
      await shot(page, `${String(width)}-03-chooser-live`)
      await page.getByRole('button', { name: /^Use as a webcam/ }).click()
      await expect(page.getByRole('status')).toHaveText('Live in your call.')
      await expect(page.getByRole('button', { name: 'Switch to Firmware' })).toBeDisabled()
      await expect(page.getByText('Stop the webcam first')).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-08-webcam-live-locked`)
    })

    test('C9: a firmware job locks the switch', async ({ page }) => {
      await fakeServer(page, { device: 'off' })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Install or update firmware/ }).click()
      await page.getByRole('button', { name: 'Next' }).click()
      await page.getByRole('radio', { name: /Olympus original/ }).check()
      await page.getByRole('button', { name: 'Next' }).click()
      await expect(page.getByRole('button', { name: 'Switch to Webcam' })).toBeDisabled()
      await expect(page.getByText('Writing, please wait')).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-06-firmware-writing-locked`)
    })

    test('C7: the webcam firmware path and back', async ({ page }) => {
      await fakeServer(page, {
        device: 'on',
        jobDone: true,
        webcam: { status: 'error', problem: 'firmware', error: 'old' },
      })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Use as a webcam/ }).click()
      await shot(page, `${String(width)}-09-webcam-firmware`)
      await page.getByRole('button', { name: 'Install the webcam firmware' }).click()
      await expect(page).toHaveTitle('EPM2Mod Firmware')
      await expect(page.getByRole('heading', { name: 'Choose what to install' })).toBeVisible()
      await page.getByRole('button', { name: 'Next' }).click()
      await page.getByRole('button', { name: 'Use the default film simulations' }).click()
      await expect(page.getByText('EPM2Mod is on the SD card.')).toBeVisible()
      await expect(page.getByRole('button', { name: 'Back to the webcam' })).toBeVisible()
      await expect(page.getByRole('button', { name: 'Close the installer' })).toHaveCount(0)
      await common(page)
      await shot(page, `${String(width)}-10-firmware-install-from-webcam`)
      await page.getByRole('button', { name: 'Back to the webcam' }).click()
      await expect(page.getByRole('heading', { name: 'Webcam' })).toBeVisible()
    })

    test('C11: no webcam here opens the installer at once, with no switch', async ({ page }) => {
      await fakeServer(page, { webcam: null })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('heading', { name: 'Where to put the files' })).toBeVisible()
      await expect(page.getByRole('button', { name: /^Switch to/ })).toHaveCount(0)
      await common(page)
      await shot(page, `${String(width)}-11-no-webcam-installer`)
    })
  })
}
