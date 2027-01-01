import { expect, test, type Page } from '@playwright/test'

// The app's modes from launch (experiments/2026-12-16-app-modes/DESIGN.md): the chooser, firmware mode and the webcam
// setup (experiments/2026-12-16-menubar/DESIGN.md), at 1280 and 390 px, with a screenshot of each state for the
// contact sheet.

const APPS = /Zoom|\bMeet\b|FaceTime|OBS|Teams|Skype|Webex/
const CARD = {
  path: '/Volumes/CARD',
  name: 'CARD',
  size: 32e9,
  free: 31e9,
  label: 'CARD',
  camera: false,
  firmware: null,
  looks: null,
}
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
  no_stabilizer: false,
  kept: null,
}

interface Opts {
  /** `null`: a server with no webcam (not the Mac app). */
  webcam?: object | null
  device?: string
  menubar?: string
  /** What the camera check answers. */
  check?: object
  jobDone?: boolean
  /** The connected camera runs a build with tethered shooting. */
  tether?: boolean
  /** The camera's build label (`GET /api/tether`): null none read, '' no EPM2Mod label. */
  label?: string | null
  /** The camera check the server already holds, and whether the camera is on the bus. */
  checked?: object
  camera?: boolean
}

/** The calls of `epm2mod serve`. */
async function fakeServer(page: Page, opts: Opts = {}) {
  const job = { value: null as object | null }
  const now = {
    check: opts.checked ?? { status: '', error: '', problem: '' },
    device: opts.device,
    menubar: opts.menubar ?? 'off',
    tether: opts.tether === true,
  }
  await page.route('/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/build')
      return route.fulfill({ json: { name: 'b', what: 'w', sha256: null, label: '2027.02.01', level: 1 } })
    if (path === '/api/cards') return route.fulfill({ json: [CARD] })
    if (path === '/api/job') return route.fulfill({ json: job.value })
    if (path === '/api/tether')
      return route.fulfill({
        json: {
          status: 'idle',
          folder: '',
          only: 'both',
          supported: now.tether,
          label: opts.label ?? null,
        },
      })
    if (path === '/api/make') {
      const { firmware } = route.request().postDataJSON() as { firmware: string }
      job.value = {
        ...JOB,
        firmware,
        done: opts.jobDone === true,
        step: opts.jobDone === true ? 2 : 1,
        ...(firmware === 'films'
          ? {
              camera_steps: [
                { id: 'eject', text: 'Eject the card (Mac: ⏏ in Finder) and take it out.' },
                { id: 'insert', text: 'Put the card in the camera and switch it on.' },
                { id: 'load-films', text: 'MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK.' },
              ],
            }
          : {}),
      }
      return route.fulfill({ json: job.value })
    }
    const action =
      route.request().method() === 'POST' ? (route.request().postDataJSON() as { action: string }).action : ''
    if (path === '/api/webcam' && opts.webcam !== null) {
      if (action === 'check') now.check = opts.check ?? { status: 'ok', error: '', problem: '' }
      return route.fulfill({
        json: {
          status: 'idle',
          error: '',
          check: now.check,
          firmware: { need: '2027.02.15', installer: true },
          ...(opts.camera === undefined ? {} : { camera: opts.camera }),
          ...opts.webcam,
        },
      })
    }
    if (path === '/api/camera-device' && now.device) {
      if (action === 'on') now.device = now.device === 'update' ? 'on' : 'waiting'
      if (action === 'menubar-on') now.menubar = 'on'
      if (action === 'remove') [now.device, now.menubar] = ['off', 'off']
      return route.fulfill({ json: { status: now.device, error: '', macos: 15, menubar: now.menubar } })
    }
    if (path === '/api/ping') return route.fulfill({ json: { ok: true } })
    return route.fulfill({ status: 404, json: { error: 'no such call' } })
  })
  return now
}

async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0)
  await page.waitForTimeout(300)
  await page.screenshot({ path: `test-results/modes/${name}.png`, fullPage: true })
}

/** C6, C13 and K14: no app names anywhere, and the header and an open menu fit the width. */
async function common(page: Page) {
  await expect(page.locator('body')).not.toContainText(APPS)
  const fits = await page.evaluate<boolean>(
    "document.querySelector('header').scrollWidth <= document.querySelector('header').clientWidth && document.documentElement.scrollWidth <= window.innerWidth && [...document.querySelectorAll('[role=menu]')].every((m) => m.getBoundingClientRect().right <= window.innerWidth)",
  )
  expect(fits).toBe(true)
}

for (const width of [1280, 390]) {
  test.describe(`at ${String(width)} px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
    })

    test('C1 and K2 to K4: the chooser, then firmware mode, and the menu both ways', async ({ page }) => {
      await fakeServer(page, { device: 'off' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('heading', { name: 'What do you want to do?' })).toBeVisible()
      await expect(page).toHaveTitle('EPM2Mod')
      await expect(page.locator('main button')).toHaveCount(3)
      await expect(page.getByRole('button', { name: 'Menu', exact: true })).toHaveCount(0)
      await common(page)
      await shot(page, `${String(width)}-01-chooser`)

      await page.getByRole('button', { name: /^Install or update firmware/ }).click()
      await expect(page.getByRole('heading', { name: 'Where to put the files' })).toBeFocused()
      await expect(page).toHaveTitle('EPM2Mod Install or update firmware')
      await expect(page.locator('header')).toContainText('Install or update firmware')
      await expect(page.locator('main')).not.toContainText(/webcam|tether/i)
      await common(page)
      await shot(page, `${String(width)}-04-firmware-start`)

      await page.getByRole('button', { name: 'Next' }).click()
      await expect(page.getByRole('heading', { name: 'Choose what to install' })).toBeVisible()
      await page.getByRole('button', { name: 'Menu' }).click()
      await expect(page.getByRole('menuitemradio', { name: 'Install or update firmware' })).toBeFocused()
      await common(page)
      await shot(page, `${String(width)}-04b-menu-open`)
      await page.getByRole('menuitemradio', { name: 'Set up the webcam' }).click()
      await expect(page.getByRole('heading', { name: 'Set up the webcam' })).toBeFocused()
      await expect(page).toHaveTitle('EPM2Mod Set up the webcam')
      await expect(page.locator('body')).not.toContainText(/installer/i)
      await common(page)

      // C10: back to the installer's step the user left
      await page.getByRole('button', { name: 'Menu' }).click()
      await page.getByRole('menuitemradio', { name: 'Install or update firmware' }).click()
      await expect(page.getByRole('heading', { name: 'Choose what to install' })).toBeVisible()
      await shot(page, `${String(width)}-05-firmware-step`)

      // K6: Home
      await page.getByRole('button', { name: 'Menu' }).click()
      await page.getByRole('menuitem', { name: 'Home' }).click()
      await expect(page.getByRole('heading', { name: 'What do you want to do?' })).toBeVisible()
    })

    test('A2 to A4: the webcam setup, step by step', async ({ page }) => {
      const now = await fakeServer(page, { device: 'off' })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Set up the webcam/ }).click()
      await expect(page.getByRole('status')).toHaveText('Connect your camera to this Mac.')
      await common(page)
      await shot(page, `${String(width)}-07-setup-1-connect`)
      await page.getByRole('button', { name: 'Check the camera' }).click()
      await expect(page.getByRole('button', { name: 'Allow the camera' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-08-setup-2-allow`)
      await page.getByRole('button', { name: 'Allow the camera' }).click()
      await expect(page.getByText('Allow the camera EPM2Mod E-PM2 on your Mac.')).toBeVisible()
      await shot(page, `${String(width)}-09-setup-2-approve`)
      now.device = 'on'
      await expect(page.getByRole('button', { name: 'Turn on the menu bar app' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-10-setup-3-menubar`)
      await page.getByRole('button', { name: 'Turn on the menu bar app' }).click()
      await expect(page.getByRole('status')).toHaveText(
        'The webcam is in your menu bar. Choose EPM2Mod E-PM2 in any video app.',
      )
      await common(page)
      await shot(page, `${String(width)}-11-setup-done`)
    })

    test('A2: no camera', async ({ page }) => {
      await fakeServer(page, {
        device: 'off',
        check: {
          status: 'error',
          problem: 'no-camera',
          error:
            "no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP on its USB screen (ImageCaptureCore sees cameras only in the user's login session)",
        },
      })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Set up the webcam/ }).click()
      await page.getByRole('button', { name: 'Check the camera' }).click()
      await expect(page.getByRole('status')).toHaveText('No Olympus camera in USB mode MTP.')
      await common(page)
      await shot(page, `${String(width)}-12-setup-no-camera`)
    })

    test('A5: a set-up webcam on the chooser, and its removal', async ({ page }) => {
      await fakeServer(page, { device: 'on', menubar: 'on' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('heading', { name: 'The webcam is set up' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-02-chooser-set-up`)
      await page.getByRole('button', { name: 'Remove the webcam' }).click()
      await expect(page.getByRole('button', { name: /^Set up the webcam/ })).toBeVisible()
      await expect(page.getByText(/The webcam has been removed/)).toBeVisible()
      await shot(page, `${String(width)}-03-chooser-removed`)
    })

    test('K5: a firmware job keeps the user in the firmware tool', async ({ page }) => {
      await fakeServer(page, { device: 'off' })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Install or update firmware/ }).click()
      await page.getByRole('button', { name: 'Next' }).click()
      await page.getByRole('radio', { name: /Olympus original/ }).check()
      await page.getByRole('button', { name: 'Next' }).click()
      await expect(page.locator('header')).toContainText('Writing, please wait')
      // the note sits beside the tool's name, not on a line of its own below it
      const note = await page.locator('header').getByText('Writing, please wait').boundingBox()
      const name = await page.locator('header').getByText('Install or update firmware').boundingBox()
      expect(note && name && note.y < name.y + name.height && note.x > name.x + name.width).toBe(true)
      await common(page)
      await shot(page, `${String(width)}-06a-firmware-writing`)
      await page.getByRole('button', { name: 'Menu' }).click()
      await expect(page.getByRole('menuitemradio', { name: 'Set up the webcam' })).toHaveAttribute(
        'aria-disabled',
        'true',
      )
      await expect(page.getByRole('menuitem', { name: 'Home' })).toHaveAttribute('aria-disabled', 'true')
      await expect(page.getByRole('menu')).toContainText('Writing, please wait')
      await common(page)
      await shot(page, `${String(width)}-06-firmware-writing-locked`)
    })

    test('C7: the webcam firmware path and back', async ({ page }) => {
      await fakeServer(page, {
        device: 'off',
        jobDone: true,
        check: {
          status: 'error',
          problem: 'firmware',
          error: "this camera runs Olympus's firmware, which has no webcam: x",
        },
      })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Set up the webcam/ }).click()
      await page.getByRole('button', { name: 'Check the camera' }).click()
      await expect(page.getByRole('button', { name: 'Install the firmware first' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-13-setup-firmware`)
      await page.getByRole('button', { name: 'Install the firmware first' }).click()
      await expect(page).toHaveTitle('EPM2Mod Install or update firmware')
      await expect(page.getByRole('heading', { name: 'Choose what to install' })).toBeVisible()
      await page.getByRole('button', { name: 'Next' }).click()
      await page.getByRole('button', { name: 'Use the default film simulations' }).click()
      await expect(page.getByText('EPM2Mod is on the SD card.')).toBeVisible()
      await expect(page.getByRole('button', { name: 'Back to the webcam setup' })).toBeVisible()
      await expect(page.getByRole('button', { name: 'Close the installer' })).toHaveCount(0)
      await common(page)
      await shot(page, `${String(width)}-14-firmware-install-from-webcam`)
      await page.getByRole('button', { name: 'Back to the webcam setup' }).click()
      await expect(page.getByRole('heading', { name: 'Set up the webcam' })).toBeVisible()
    })

    test('C11: no webcam here opens the installer at once, with no Home', async ({ page }) => {
      await fakeServer(page, { webcam: null })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('heading', { name: 'Where to put the files' })).toBeVisible()
      await page.getByRole('button', { name: 'Menu' }).click()
      await expect(page.getByRole('menuitem', { name: 'Home' })).toHaveCount(0)
      await page.keyboard.press('Escape')
      await common(page)
      await shot(page, `${String(width)}-15-no-webcam-installer`)
    })

    test('K8 and K10: tethered shooting appears with a camera that has it, and stays while open', async ({ page }) => {
      const now = await fakeServer(page, { device: 'off' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('heading', { name: 'What do you want to do?' })).toBeVisible()
      await expect(page.locator('main button')).toHaveCount(3)
      now.tether = true
      await expect(page.locator('main button')).toHaveCount(4, { timeout: 5000 })
      await common(page)
      await shot(page, `${String(width)}-16-chooser-tether`)
      await page.getByRole('button', { name: /^Tethered shooting/ }).click()
      await expect(page.getByRole('heading', { name: 'Where should the photos go?' })).toBeFocused()
      await expect(page).toHaveTitle('EPM2Mod Tethered shooting')
      now.tether = false
      await page.waitForTimeout(3500)
      await page.getByRole('button', { name: 'Menu' }).click()
      await expect(page.getByRole('menuitemradio', { name: 'Tethered shooting' })).toHaveAttribute(
        'aria-checked',
        'true',
      )
      await common(page)
      await shot(page, `${String(width)}-17-tether-menu`)
      await page.getByRole('menuitemradio', { name: 'Set up the webcam' }).click()
      await page.getByRole('button', { name: 'Menu' }).click()
      await expect(page.getByRole('menuitemradio', { name: 'Tethered shooting' })).toHaveCount(0)
    })
  })
}

for (const width of [1280, 390]) {
  test.describe(`live state and Film simulations at ${String(width)} px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
    })

    test('the set-up card offers to start a stopped menu bar app, also in the menu', async ({ page }) => {
      await fakeServer(page, { device: 'on', menubar: 'stopped' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByText('The menu bar app is not running.')).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-20-card-menubar-stopped`)
      await page.getByRole('button', { name: /^Install or update firmware/ }).click()
      await page.getByRole('button', { name: 'Menu' }).click()
      await expect(page.getByRole('menuitem', { name: 'Start the menu bar app' })).toBeVisible()
      await shot(page, `${String(width)}-21-menu-start-menubar`)
    })

    test("the set-up card offers to update an earlier copy's camera", async ({ page }) => {
      await fakeServer(page, { device: 'update', menubar: 'on' })
      await page.goto('/#token=t0k3n')
      await expect(page.getByRole('button', { name: 'Update the webcam' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-22-card-update`)
      await page.getByRole('button', { name: 'Update the webcam' }).click()
      await expect(page.getByText(/icon in the menu bar/)).toBeVisible()
    })

    test('the setup says which steps are done, and step 1 follows the cable', async ({ page }) => {
      await fakeServer(page, {
        device: 'on',
        menubar: 'stopped',
        camera: true,
        checked: { status: 'ok', error: '', problem: '' },
      })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Install or update firmware/ }).click()
      await page.getByRole('button', { name: 'Menu' }).click()
      await page.getByRole('menuitemradio', { name: 'Set up the webcam' }).click()
      await expect(page.getByText('Steps 1 and 2 are already complete on this Mac.')).toBeVisible()
      await expect(page.getByRole('button', { name: 'Start the menu bar app' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-23-setup-resumed-step-3`)
    })

    test('Film simulations: choose, card, write, load', async ({ page }) => {
      await fakeServer(page, { device: 'off', jobDone: true })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Film simulations/ }).click()
      await expect(page.getByRole('heading', { name: 'Choose the film simulations' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-30-film-choose`)
      await page.getByRole('button', { name: 'Next' }).click()
      await expect(page.getByRole('heading', { name: 'Where to put the files' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-31-film-where`)
      await page.getByRole('button', { name: 'Write to SD card' }).click()
      await expect(page.getByRole('heading', { name: 'Load on the camera' })).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-33-film-load`)
      await page.getByRole('button', { name: 'Done' }).click()
      await expect(page.getByRole('heading', { name: 'What do you want to do?' })).toBeVisible()
    })

    test('Film simulations: writing, and a camera without EPM2Mod', async ({ page }) => {
      await fakeServer(page, { device: 'off', label: '' })
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Film simulations/ }).click()
      await expect(page.getByText(/does not report EPM2Mod firmware/)).toBeVisible()
      await common(page)
      await shot(page, `${String(width)}-34-film-no-epm2mod`)
      await page.getByRole('button', { name: 'Next' }).click()
      await page.getByRole('button', { name: 'Write to SD card' }).click()
      await expect(page.getByRole('heading', { name: 'Writing' })).toBeVisible()
      await expect(page.locator('header')).toContainText('Writing, please wait')
      await common(page)
      await shot(page, `${String(width)}-32-film-writing`)
    })
  })
}
