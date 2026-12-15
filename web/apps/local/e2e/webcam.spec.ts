import { expect, test, type Page } from '@playwright/test'

type Status = 'idle' | 'starting' | 'streaming' | 'waiting' | 'stopping' | 'stopped' | 'error'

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
    width: 1280,
    fps: 0,
    viewers: 0,
    calls: 0,
    address: 'http://127.0.0.1:8484',
    problem: '',
    firmware: { need: '2026.12.20', installer: true },
  }
  const sent: unknown[] = []
  // null: an app without the camera for calls (404), as on Linux or from a checkout
  const device: { value: { status: string; error: string; macos: number } | null } = { value: null }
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
        Object.assign(cam, body.action === 'start' ? { status: 'starting', width: body.width } : { status: 'stopped' })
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
  await page.waitForTimeout(400)
  await page.screenshot({ path: `test-results/webcam/${name}.png`, fullPage: true })
}

for (const width of [1280, 390]) {
  test(`every state of the webcam page at ${String(width)} px`, async ({ page, context }) => {
    await context.grantPermissions(['clipboard-read', 'clipboard-write'])
    await page.setViewportSize({ width, height: 900 })
    const { cam, sent } = await fakeServer(page)
    await page.goto('/#token=t0k3n')
    await page.getByRole('button', { name: 'Use the camera as a webcam' }).click()
    await expect(page.getByRole('status')).toHaveText('Not started. Do steps 1 and 2.')
    await shot(page, `${String(width)}-1-idle`)
    await page.getByRole('radio', { name: /Full HD/ }).check()
    await page.getByRole('button', { name: 'Start' }).click()
    await expect(page.getByRole('status')).toContainText('Starting the camera.')
    await expect(page.getByText('Looking for the camera.')).toBeVisible()
    await shot(page, `${String(width)}-2-starting`)
    Object.assign(cam, { status: 'streaming', fps: 29.9 })
    await expect(page.getByRole('status')).toContainText('OBS does not show the picture yet')
    await expect(page.getByRole('img', { name: 'What the camera sees' })).toBeVisible()
    await page.getByRole('button', { name: 'Copy', exact: true }).first().click()
    await expect
      .poll(() => page.evaluate<string>('navigator.clipboard.readText()'))
      .toBe('http://127.0.0.1:8484/stream.mjpg')
    await page.getByText('OBS still shows black after 10 seconds?').click()
    await page.getByRole('button', { name: 'Copy', exact: true }).last().click()
    await expect.poll(() => page.evaluate<string>('navigator.clipboard.readText()')).toBe('http://127.0.0.1:8484/')
    await expect(page.getByRole('button', { name: 'Copied', exact: true })).toHaveCount(1)
    await shot(page, `${String(width)}-3-live`)
    cam.viewers = 1
    await expect(page.getByRole('status')).toContainText('OBS is receiving the picture')
    await expect(page.getByText('OBS shows the picture.')).toBeVisible()
    await expect(page.getByText('http://127.0.0.1:8484/stream.mjpg')).toBeVisible()
    await shot(page, `${String(width)}-4-obs`)
    Object.assign(cam, { status: 'waiting', fps: 0, viewers: 0, error: '', problem: '' })
    await expect(page.getByRole('status')).toContainText('The camera stopped answering')
    await shot(page, `${String(width)}-5-unplugged`)
    Object.assign(cam, { status: 'streaming', fps: 29.9, viewers: 1 })
    await page.getByRole('button', { name: 'Stop' }).click()
    await expect(page.getByRole('status')).toContainText('Stopped.')
    await shot(page, `${String(width)}-6-stopped`)
    // the server's own sentences (cli/src/epm2mod: macptp, cammovie)
    Object.assign(cam, {
      status: 'error',
      error:
        'no Olympus camera in USB mode MTP: unplug the cable, switch the camera off, plug the cable straight into this Mac (not into a hub or dock), switch the camera on, and on its USB screen press up or down to MTP, then press OK',
    })
    await expect(page.getByRole('status')).toContainText('Problem: No Olympus camera in USB mode MTP: unplug the cable')
    await shot(page, `${String(width)}-6b-no-camera`)
    Object.assign(cam, {
      status: 'error',
      error:
        "battery low (pwr level 0x5): the camera does not charge over USB: unplug the cable, take the battery out, charge it in the camera's charger and put it back",
    })
    await expect(page.getByRole('status')).toContainText(
      "charge it in the camera's charger and put it back. Then select Start.",
    )
    await shot(page, `${String(width)}-6c-low-battery`)
    Object.assign(cam, {
      status: 'error',
      problem: 'firmware',
      error:
        'this camera runs EPM2Mod 2026.11.20, which has no webcam: write EPM2Mod 2026.12.20 to the card with this installer, update the camera from the card as its steps show, then plug the camera in again',
    })
    await expect(page.getByRole('status')).toContainText('write EPM2Mod 2026.12.20 to the card with this installer')
    await expect(page.getByRole('button', { name: 'Write the webcam firmware to the card' })).toBeEnabled()
    await shot(page, `${String(width)}-7-wrong-firmware`)
    expect(sent).toEqual([
      { action: 'start', width: 1920 },
      { action: 'stop', width: 1920 },
    ])
  })
}

for (const width of [1280, 390]) {
  test(`every state of the camera for Zoom, Meet and FaceTime at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    const { cam, sent, device } = await fakeServer(page)
    device.value = { status: 'move', error: '', macos: 15 }
    await page.goto('/#token=t0k3n')
    await page.getByRole('button', { name: 'Use the camera as a webcam' }).click()
    const toggle = page.getByRole('switch', { name: 'Use in Zoom, Meet and FaceTime' })
    await expect(page.getByText(/Drag the EPM2Mod icon onto the Applications/)).toBeVisible()
    await expect(toggle).toHaveCount(0)
    await expect(page.getByRole('status')).toHaveText('Not started. Do step 1 first.')
    await shot(page, `${String(width)}-c1-move`)
    device.value = { status: 'off', error: '', macos: 15 }
    await expect(toggle).toBeEnabled()
    await expect(page.getByText(/Start Virtual Camera/)).toHaveCount(0)
    await shot(page, `${String(width)}-c2-off`)
    await toggle.click()
    await expect(page.getByText('Turning on.')).toBeVisible()
    device.value.status = 'waiting'
    await expect(page.getByRole('button', { name: 'Open System Settings' })).toBeVisible()
    await expect(page.getByText(/Scroll down to Camera Extensions/)).toBeVisible()
    await shot(page, `${String(width)}-c3-waiting-macos15`)
    device.value.macos = 14
    await expect(page.getByText(/System software from application EPM2Mod was blocked/)).toBeVisible()
    await shot(page, `${String(width)}-c4-waiting-macos14`)
    await page.getByRole('button', { name: 'Open System Settings' }).click()
    device.value = { status: 'on', error: '', macos: 15 }
    await expect(page.getByText('On. If a call app is open, make it see the camera:')).toBeVisible()
    await shot(page, `${String(width)}-c5-on`)
    Object.assign(cam, { status: 'streaming', fps: 29.9 })
    await expect(page.getByRole('status')).toHaveText('Live. In your call, choose EPM2Mod E-PM2 as the camera:')
    await shot(page, `${String(width)}-c6-live-no-call`)
    Object.assign(cam, { calls: 1 })
    await expect(page.getByRole('status')).toHaveText(
      'Live. Your call is receiving the picture. When you are done, select Stop.',
    )
    await shot(page, `${String(width)}-c7-live-call`)
    cam.viewers = 1
    await page.getByText('For OBS Studio').click()
    await expect(page.getByText('OBS shows the picture.')).toBeVisible()
    await expect(page.getByText('http://127.0.0.1:8484/stream.mjpg')).toBeVisible()
    await shot(page, `${String(width)}-c7b-live-call-obs`)
    cam.viewers = 0
    await page.getByText('For OBS Studio').click()
    Object.assign(cam, { status: 'idle', fps: 0, calls: 0 })
    device.value = {
      status: 'error',
      error: 'failed: The operation couldn’t be completed. (OSSystemExtensionError 8)',
      macos: 15,
    }
    await expect(page.getByText(/^Problem: Your Mac did not accept/)).toBeVisible()
    await expect(page.getByRole('link', { name: 'Download EPM2Mod again' })).toHaveAttribute(
      'href',
      'https://github.com/cfu288/EPM2Mod/releases/latest',
    )
    await shot(page, `${String(width)}-c8-error`)
    device.value = { status: 'on', error: '', macos: 15 }
    await expect(toggle).toBeChecked()
    await toggle.click()
    await expect(page.getByText('Turning off.')).toBeVisible()
    device.value.status = 'off'
    await expect(toggle).not.toBeChecked()
    await expect(page.getByText(/To use the camera in Zoom, Meet or FaceTime again, check this box/)).toBeVisible()
    await expect(page.getByRole('status')).toHaveText(
      'EPM2Mod E-PM2 is removed. If Zoom is open, select Zoom > Quit Zoom (FaceTime: FaceTime > Quit FaceTime; Meet: reload its tab) so the camera leaves its list.',
    )
    await shot(page, `${String(width)}-c9-removed`)
    device.value = { status: 'move', error: '', macos: 15 }
    await page.getByRole('button', { name: 'Close EPM2Mod' }).click()
    await expect(page.getByRole('heading', { name: 'EPM2Mod is closed' })).toBeVisible()
    await expect(page.getByText(/Open Finder, select Applications, and open EPM2Mod/)).toBeVisible()
    await shot(page, `${String(width)}-c10-closed`)
    device.value = { status: 'error', error: 'failed: x (OSSystemExtensionError 8)', macos: 15 }
    await page.reload()
    await page.getByRole('button', { name: 'Use the camera as a webcam' }).click()
    await expect(page.getByText(/^Problem: Your Mac did not accept/)).toBeVisible()
    await page.getByRole('button', { name: 'Close EPM2Mod' }).click()
    await expect(page.getByText(/If your Mac asks, select Replace/).first()).toBeVisible()
    await shot(page, `${String(width)}-c11-closed-after-problem`)
    expect(sent).toEqual([{ action: 'on' }, { action: 'settings' }, { action: 'off' }])
  })
}
