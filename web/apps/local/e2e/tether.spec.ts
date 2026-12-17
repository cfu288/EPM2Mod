import { expect, test, type Page } from '@playwright/test'

type Status = 'idle' | 'waiting' | 'connected' | 'reconnecting' | 'stopped' | 'failed'

/** Answer the tether calls of `epm2mod serve`; `next` sets what the next poll answers. */
async function fakeServer(page: Page) {
  const run = {
    status: 'idle' as Status,
    available: true,
    supported: true,
    folder: '',
    only: 'both',
    photos: 0,
    files: 0,
    last: null as string | null,
    error: null as string | null,
  }
  let chosen = 0
  await page.route('/api/**', async (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/build') return route.fulfill({ json: { name: 'b', what: 'w', sha256: null } })
    if (path === '/api/cards') return route.fulfill({ json: [] })
    if (path === '/api/tether') return route.fulfill({ json: run })
    if (path === '/api/tether/start') {
      const body = route.request().postDataJSON() as { folder: string; only: string }
      Object.assign(run, {
        photos: 0,
        files: 0,
        skipped: 0,
        last_skipped: null,
        last: null,
        status: 'waiting',
        folder: body.folder,
        only: body.only,
        error: 'no Olympus camera in USB mode MTP',
      })
      return route.fulfill({ status: 202, json: run })
    }
    if (path === '/api/tether/shoot') {
      run.photos += 1
      run.files += run.only === 'both' ? 2 : 1
      run.last = `${run.folder}/P101000${String(run.photos)}.ORF`
      return route.fulfill({ json: run })
    }
    if (path === '/api/tether/stop') {
      run.status = 'stopped'
      return route.fulfill({ json: run })
    }
    if (path === '/api/tether/open') return route.fulfill({ json: { ok: true } })
    if (path === '/api/tether/choose') {
      chosen += 1
      return route.fulfill({ json: { folder: `/path/to/Studio/Session ${String(11 + chosen)}/Capture` } })
    }
    return route.fulfill({ status: 404, json: { error: 'no such call' } })
  })
  return run
}

/** A screenshot once the buttons' colour transitions are over, with the mouse off every button. */
async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0)
  await page.waitForTimeout(400)
  await page.screenshot({ path: `test-results/tether/${name}.png`, fullPage: true })
}

for (const width of [1280, 390]) {
  test(`every state of the tether page at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    const run = await fakeServer(page)
    await page.goto('/#token=t0k3n')
    await page.getByRole('button', { name: 'Menu' }).click()
    await page.getByRole('menuitemradio', { name: 'Tethered shooting' }).click()
    await expect(page.getByLabel('Folder for the photos')).toHaveValue('')
    await expect(page.getByRole('button', { name: 'Start' })).toBeDisabled()
    await shot(page, `${String(width)}-1-setup`)
    await page.getByRole('button', { name: 'Choose…' }).click()
    await page.getByRole('radio', { name: 'RAW only' }).check()
    await expect(page.getByLabel('Folder for the photos')).toHaveValue('/path/to/Studio/Session 12/Capture')
    await page.getByRole('button', { name: 'Start' }).click()
    await expect(page.getByRole('status')).toHaveText('Waiting for the camera.')
    await shot(page, `${String(width)}-2-waiting`)
    run.status = 'connected'
    run.error = null
    Object.assign(run, { camera_saves: 'both' })
    await expect(page.getByRole('status')).toContainText('Connected to the camera.')
    await shot(page, `${String(width)}-3-connected`)
    await page.getByRole('button', { name: 'Take a photo' }).click()
    await page.getByRole('button', { name: 'Take a photo' }).click()
    await expect(page.getByText('2 photos received, the last one P1010002')).toBeVisible()
    Object.assign(run, { skipped: 2, last_skipped: 'P1010002.JPG' })
    await expect(page.getByText("The JPEG files stay on the camera's card: you chose RAW only.")).toBeVisible()
    await shot(page, `${String(width)}-4-received`)
    run.status = 'reconnecting'
    Object.assign(run, { wait_left: 252 })
    await expect(page.getByText('within 4 min 12 s', { exact: false })).toBeVisible()
    await shot(page, `${String(width)}-5-reconnecting`)
    run.status = 'connected'
    await page.getByRole('button', { name: 'Take a photo' }).click()
    await expect(page.getByText('3 photos received, the last one P1010003')).toBeVisible()
    Object.assign(run, { skipped: 3, last_skipped: 'P1010003.JPG' })
    await page.getByRole('button', { name: 'Stop tethering' }).click()
    await expect(page.getByRole('status')).toHaveText(
      'Stopped. The photos received are in the folder. You can unplug the camera.',
    )
    await expect(page.getByText("The JPEG files stay on the camera's card: you chose RAW only.")).toBeVisible()
    await shot(page, `${String(width)}-6-stopped`)
    await page.getByRole('button', { name: 'Change folder or settings' }).click()
    await expect(page.getByLabel('Folder for the photos')).toHaveValue('/path/to/Studio/Session 12/Capture')
    await shot(page, `${String(width)}-7-new-session`)
    await page.getByRole('button', { name: 'Choose…' }).click()
    await expect(page.getByLabel('Folder for the photos')).toHaveValue('/path/to/Studio/Session 13/Capture')
    await page.getByRole('button', { name: 'Start' }).click()
    run.status = 'connected'
    await expect(page.getByRole('status')).toContainText('Connected to the camera.')
    run.status = 'reconnecting'
    await expect(page.getByRole('status')).toContainText('disconnected')
    run.status = 'failed'
    run.error = 'the camera did not come back within 5 minutes, so tethering stopped'
    await expect(page.getByRole('status')).toContainText('so tethering stopped')
    await shot(page, `${String(width)}-8-failed`)
    await page.getByRole('button', { name: 'Start again in this folder' }).click()
    await expect(page.getByRole('status')).toHaveText('Waiting for the camera.')
    Object.assign(run, { status: 'connected', error: null, camera_saves: 'jpeg' })
    await expect(page.getByRole('alert')).toContainText('you keep RAW only')
    await shot(page, `${String(width)}-9-nothing-kept`)
    await page.getByRole('button', { name: 'Stop tethering' }).click()
    await page.getByRole('button', { name: 'Change folder or settings' }).click()
    await expect(page.getByLabel('Folder for the photos')).toHaveValue('/path/to/Studio/Session 13/Capture')
  })
}
