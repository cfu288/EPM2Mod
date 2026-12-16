import { expect, test, type Page } from '@playwright/test'

type Status = 'idle' | 'starting' | 'streaming' | 'waiting' | 'stopping' | 'stopped' | 'error'
interface Device {
  status: string
  error: string
  macos: number
}

// A one-pixel JPEG stands in for the camera's picture.
const JPEG = Buffer.from(
  '/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA=',
  'base64',
)

/** Answer the webcam calls of `epm2mod serve`; the test sets what the next poll answers. */
async function fakeServer(page: Page) {
  const cam = {
    status: 'idle' as Status,
    error: '',
    width: 1920,
    fps: 0,
    viewers: 0,
    calls: 0,
    paused: false,
    warning: false,
    address: 'http://127.0.0.1:8484',
    problem: '',
    firmware: { need: '2026.12.20', installer: true },
  }
  const sent: unknown[] = []
  // null: an app without the camera for video apps (404), as from a checkout
  const device: { value: Device | null } = { value: null }
  await page.route('/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/camera-device') {
      if (device.value === null) return route.fulfill({ status: 404, json: { error: 'no such call' } })
      if (route.request().method() === 'POST') {
        const body = route.request().postDataJSON() as { action: string }
        sent.push(body)
        if (body.action === 'on') device.value.status = 'turning-on'
        if (body.action === 'off') device.value.status = 'turning-off'
        return route.fulfill({ status: 202, json: device.value })
      }
      return route.fulfill({ json: device.value })
    }
    if (path === '/api/build') return route.fulfill({ json: { name: 'b', what: 'w', sha256: null } })
    if (path === '/api/cards') return route.fulfill({ json: [] })
    if (path === '/api/job') return route.fulfill({ json: null })
    if (path === '/api/tether') return route.fulfill({ json: { status: 'idle', folder: '' } })
    if (path === '/api/webcam') {
      if (route.request().method() === 'POST') {
        const body = route.request().postDataJSON() as { action: string; width: number }
        sent.push(body)
        if (body.action === 'start') Object.assign(cam, { status: 'starting', width: body.width })
        if (body.action === 'stop') cam.status = 'stopped'
        return route.fulfill({ status: 202, json: cam })
      }
      return route.fulfill({ json: cam })
    }
    return route.fulfill({ status: 404, json: { error: 'no such call' } })
  })
  await page.route('/webcam/stream.mjpg*', (route) => route.fulfill({ contentType: 'image/jpeg', body: JPEG }))
  return { cam, sent, device }
}

/** A screenshot once the buttons' colour transitions are over, with the mouse off every button. */
async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0)
  await page.waitForTimeout(300)
  await page.screenshot({ path: `test-results/webcam/${name}.png`, fullPage: true })
}

const ON: Device = { status: 'on', error: '', macos: 15 }
const NO_CAMERA =
  'no Olympus camera in USB mode MTP: unplug the cable, switch the camera off, plug the cable straight into this Mac (not into a hub or dock), switch the camera on, and on its USB screen press up or down to MTP, then press OK'
const BATTERY =
  "battery low (pwr level 0x5): the camera does not charge over USB: unplug the cable, take the battery out, charge it in the camera's charger and put it back"

/** Every screen of DESIGN.md section 2: its name, the server's and the extension's state, and its line. */
const STATES: {
  name: string
  cam?: object
  device?: Device | null
  line: RegExp
  /** The small line under it. */
  hint?: string
  settings?: boolean
  /** Press Stop after the webcam started by itself. */
  stop?: boolean
}[] = [
  {
    name: '01-firmware',
    cam: { status: 'error', problem: 'firmware', error: 'old' },
    device: ON,
    line: /needs the webcam firmware: EPM2Mod 2026\.12\.20/,
  },
  {
    name: '02-move',
    device: { status: 'move', error: '', macos: 15 },
    line: /move EPM2Mod to your Applications folder/,
  },
  { name: '03-turn-on', device: { status: 'off', error: '', macos: 15 }, line: /^Add the camera EPM2Mod E-PM2/ },
  { name: '04-approve-macos15', device: { status: 'waiting', error: '', macos: 15 }, line: /^Allow the camera/ },
  { name: '05-approve-macos14', device: { status: 'waiting', error: '', macos: 14 }, line: /^Allow the camera/ },
  {
    name: '06-ext-problem',
    device: { status: 'error', error: 'failed: x (OSSystemExtensionError 13)', macos: 15 },
    line: /needs your password/,
  },
  {
    name: '07-new-copy',
    device: { status: 'error', error: 'failed: x (OSSystemExtensionError 8)', macos: 15 },
    line: /did not accept this copy/,
  },
  { name: '08-opens-starting', device: ON, line: /^Connecting…$/ },
  { name: '09-opens-without-extension', device: null, line: /^Connecting…$/ },
  { name: '10-connecting', cam: { status: 'starting' }, device: ON, line: /^Connecting…$/ },
  {
    name: '11-live-no-call',
    cam: { status: 'streaming', fps: 29.9 },
    device: ON,
    line: /^Live$/,
    hint: 'In your video app, choose the camera EPM2Mod E‑PM2.',
  },
  { name: '12-live-call', cam: { status: 'streaming', fps: 29.9, calls: 1 }, device: ON, line: /^Live$/ },
  {
    name: '13-live-stream-settings',
    cam: { status: 'streaming', fps: 29.9, viewers: 1 },
    device: null,
    line: /^Live$/,
    settings: true,
  },
  {
    name: '14-photo',
    cam: { status: 'streaming', paused: true, calls: 1 },
    device: ON,
    line: /^Paused: the camera is saving a photo$/,
  },
  {
    name: '15-warm',
    cam: { status: 'streaming', warning: true, calls: 1 },
    device: ON,
    line: /^Live: the camera is warm/,
  },
  { name: '16-unplugged', cam: { status: 'waiting' }, device: ON, line: /^Camera disconnected/ },
  { name: '17-stopping', cam: { status: 'stopping' }, device: ON, line: /^Stopping…$/ },
  { name: '18-stopped', device: ON, line: /^Stopped$/, stop: true },
  {
    name: '19-no-camera',
    cam: { status: 'error', error: NO_CAMERA },
    device: ON,
    line: /^No Olympus camera in USB mode MTP\.$/,
  },
  {
    name: '20-low-battery',
    cam: { status: 'error', error: BATTERY },
    device: ON,
    line: /^Battery low\.$/,
  },
  { name: '21-stopped-settings', device: ON, line: /^Stopped$/, stop: true, settings: true },
]

for (const width of [1280, 390]) {
  for (const state of STATES) {
    test(`${state.name} at ${String(width)} px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      const { cam, device } = await fakeServer(page)
      Object.assign(cam, state.cam ?? {})
      device.value = state.device === undefined ? null : state.device && { ...state.device }
      await page.goto('/#token=t0k3n')
      await page.getByRole('button', { name: /^Use as a webcam/ }).click()
      if (state.stop) await page.getByRole('button', { name: 'Stop' }).click()
      await expect(page.getByRole('status')).toHaveText(state.line)
      if (state.hint) await expect(page.getByText(state.hint)).toBeVisible()
      // W2: no empty picture box
      await expect(page.getByText('No picture')).toHaveCount(0)
      // A1: at most one primary button on every screen
      expect(await page.locator('main button.bg-ink').count()).toBeLessThanOrEqual(1)
      // C5, C6: the webcam mode names no installer and no third-party app
      await expect(page).toHaveTitle('EPM2Mod Webcam')
      await expect(page.locator('body')).not.toContainText(/installer/i)
      await expect(page.locator('body')).not.toContainText(/Zoom|\bMeet\b|FaceTime|OBS|Teams|Skype|Webex/)
      if (state.settings) await page.getByText('Settings', { exact: true }).click()
      await shot(page, `${String(width)}-${state.name}`)
    })
  }
}

test('the webcam starts on open; Copy, Stop and Start send what the server needs', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  const { cam, sent, device } = await fakeServer(page)
  device.value = { ...ON }
  await page.goto('/#token=t0k3n')
  await page.getByRole('button', { name: /^Use as a webcam/ }).click()
  await expect(page.getByRole('status')).toHaveText('Connecting…')
  Object.assign(cam, { status: 'streaming', fps: 29.9 })
  await expect(page.getByRole('img', { name: 'What the camera sees' })).toBeVisible()
  await page.getByText('Settings', { exact: true }).click()
  await page.getByRole('button', { name: 'Copy', exact: true }).first().click()
  await expect
    .poll(() => page.evaluate<string>('navigator.clipboard.readText()'))
    .toBe('http://127.0.0.1:8484/stream.mjpg')
  await page.getByRole('button', { name: 'Stop' }).click()
  await expect(page.getByRole('status')).toHaveText('Stopped')
  await expect(page.getByRole('img')).toHaveCount(0)
  await page.getByRole('radio', { name: /^HD/ }).check()
  await page.getByRole('button', { name: 'Start' }).click()
  await expect(page.getByRole('status')).toHaveText('Connecting…')
  expect(sent).toEqual([
    { action: 'start', width: 1920 },
    { action: 'stop', width: 1920 },
    { action: 'size', width: 1280 },
    { action: 'start', width: 1280 },
  ])
})

for (const width of [1280, 390]) {
  test(`the closed screen after Close EPM2Mod at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    const { device } = await fakeServer(page)
    device.value = { status: 'move', error: '', macos: 15 }
    await page.goto('/#token=t0k3n')
    await page.getByRole('button', { name: /^Use as a webcam/ }).click()
    await page.getByRole('button', { name: 'Close EPM2Mod' }).click()
    await expect(page.getByRole('heading', { name: 'EPM2Mod is closed' })).toBeVisible()
    // a closed app has no switch to the other mode
    await expect(page.getByRole('button', { name: /^Switch to/ })).toHaveCount(0)
    await shot(page, `${String(width)}-22-closed`)
  })
}
