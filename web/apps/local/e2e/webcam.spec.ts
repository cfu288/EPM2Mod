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
    address: 'http://127.0.0.1:8484',
    problem: '',
  }
  const sent: unknown[] = []
  await page.route('/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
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
  return { cam, sent }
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
    await shot(page, `${String(width)}-3-live`)
    cam.viewers = 1
    await expect(page.getByRole('status')).toContainText('OBS is receiving the picture')
    await expect(page.getByText('OBS shows the picture.')).toBeVisible()
    await shot(page, `${String(width)}-4-obs`)
    Object.assign(cam, { status: 'waiting', fps: 0, viewers: 0 })
    await expect(page.getByRole('status')).toContainText('The camera is unplugged')
    await shot(page, `${String(width)}-5-unplugged`)
    Object.assign(cam, { status: 'streaming', fps: 29.9, viewers: 1 })
    await page.getByRole('button', { name: 'Stop' }).click()
    await expect(page.getByRole('status')).toContainText('Stopped.')
    await shot(page, `${String(width)}-6-stopped`)
    Object.assign(cam, {
      status: 'error',
      error:
        "no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP on its USB screen (ImageCaptureCore sees cameras only in the user's login session)",
    })
    await expect(page.getByRole('status')).toHaveText(
      'Problem: No Olympus camera in USB mode MTP: connect it, switch it on and choose MTP on its USB screen. Then select Start.',
    )
    await shot(page, `${String(width)}-6b-no-camera`)
    Object.assign(cam, {
      status: 'error',
      problem: 'firmware',
      error:
        "this camera runs EPM2Mod 2026.11.20, which has no webcam: install this installer's firmware (select Back to the installer and follow its steps), then plug the camera in again",
    })
    await expect(page.getByRole('status')).toContainText("install this installer's firmware")
    await expect(page.getByRole('button', { name: 'Back to the installer' }).first()).toBeEnabled()
    await shot(page, `${String(width)}-7-wrong-firmware`)
    expect(sent).toEqual([
      { action: 'start', width: 1920 },
      { action: 'stop', width: 1920 },
    ])
  })
}
