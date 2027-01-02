import { expect, test, type Page } from '@playwright/test'

const CARD = {
  path: '/media/u/CARD',
  name: 'CARD',
  size: 32e9,
  free: 31e9,
  label: 'CARD, 32.0 GB (31.0 GB free), /media/u/CARD',
  camera: false,
  firmware: null,
  looks: null as object[] | null,
}

/** Answer the calls of `epm2mod serve`; a job ends at its second poll. Returns the bodies of /api/make. */
async function fakeServer(page: Page, looks: object[] | null = null) {
  const made: { firmware: string; choices: string[]; card: string | null; no_stabilizer: boolean }[] = []
  let polls = 0
  const job = (done: boolean) => {
    const body = made.at(-1)
    return {
      job: made.length,
      firmware: body?.firmware ?? 'epm2mod',
      lines: done ? ['1/5 stock firmware: ok', '5/5 card-looks-4'] : ['1/5 stock firmware: ok'],
      step: done ? 5 : 1,
      steps: 5,
      done,
      error: null,
      no_stabilizer: body?.no_stabilizer ?? false,
      sha256: 'ab'.repeat(32),
      card: body?.card ?? null,
      files: ['DCOLYMP/E1019999.BIN', ...(body?.choices.length ? ['EPM2LOOK.BIN'] : [])],
      // as cli/src/epm2mod/camera_steps.py makes them, cut to the ones the tests read
      camera_steps: done
        ? [
            ...(body?.card == null
              ? [{ id: 'copy', text: 'Copy DCOLYMP and EPM2LOOK.BIN to the top of the SD card.' }]
              : []),
            ...(body?.card == null
              ? []
              : [
                  {
                    id: 'eject',
                    text: 'Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.',
                  },
                ]),
            {
              id: 'insert',
              text: 'Open the cover on the bottom of the camera, insert a charged battery and the SD card, and close the cover.',
            },
            {
              id: 'flash',
              text: 'Press and hold OK (the center of the arrow pad). While holding OK, press and hold ON/OFF too.',
            },
            {
              id: 'wait',
              text: 'Wait 1 to 2 minutes until the light blinks. Do not touch or turn off the camera while the light is lit.',
            },
            { id: 'restart', text: 'Press ON/OFF to turn the camera off, then press it again to turn it back on.' },
            {
              id: 'check-firmware',
              text: 'Find the MENU button at the lower left of the arrow pad. Go to MENU → SETUP → wrench tab → Firmware and check that it reads Body : 1.6  EPM2Mod 2026.12.30.',
            },
            {
              id: 'load-films',
              text: 'If MENU → SETUP has no Custom Menu tab (gears icon), turn it on first: MENU → SETUP → Setup Menu (wrench tab) → Menu Display → Custom Menu → On. Then go to MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK. The row reads Loaded.',
            },
          ]
        : [],
      // as Outcome.slots of cli/src/epm2mod/pipeline.py makes them
      slots: done
        ? (body?.choices ?? []).map((choice, index) => ({
            art: index + 1,
            entry: 'Pop Art',
            film: choice.endsWith('=olympus') ? null : choice.split('=')[1],
          }))
        : [],
    }
  }
  await page.route('/api/**', async (route) => {
    const request = route.request()
    expect(request.headers()['x-epm2-token']).toBe('t0k3n')
    const path = new URL(request.url()).pathname
    if (path === '/api/build')
      return route.fulfill({
        json: { name: 'card-looks-4', what: 'Film simulations', sha256: null, label: '2027.02.01', level: 1 },
      })
    if (path === '/api/cards') return route.fulfill({ json: [{ ...CARD, looks }] })
    if (path === '/api/make') {
      made.push(request.postDataJSON() as (typeof made)[number])
      polls = 0
      return route.fulfill({ status: 202, json: job(false) })
    }
    if (path === '/api/job') {
      polls += 1
      return route.fulfill({ json: job(polls >= 2) })
    }
    if (path === '/api/zip') return route.fulfill({ body: 'PK', contentType: 'application/zip' })
    return route.fulfill({ status: 404, json: { error: 'no such call' } })
  })
  return made
}

test('writes EPM2Mod with the default films to the card and shows the progress', async ({ page }) => {
  const made = await fakeServer(page)
  await page.goto('/#token=t0k3n')
  await expect(page.getByRole('combobox', { name: 'Card' })).toHaveValue(CARD.path)
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('button', { name: 'Add film simulations' }).click()
  await expect(page.getByRole('heading', { name: 'Building' })).toBeVisible()
  await expect(
    page
      .getByRole('list', { name: 'Progress' })
      .getByRole('listitem')
      .filter({ hasText: 'Download original Olympus firmware' }),
  ).toContainText('✓')
  await expect(page.getByRole('heading', { name: 'Install on the camera' })).toBeVisible()
  expect(made[0]?.choices).toHaveLength(12)
  await expect(page.getByRole('list', { name: 'Install steps' })).toContainText('Load Looks → Load → OK.')
})

test('customizes the films and downloads the zip', async ({ page }) => {
  const made = await fakeServer(page)
  await page.goto('/#token=t0k3n')
  await page.getByRole('radio', { name: /Download a zip/ }).check()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('button', { name: 'edit this list' }).click()
  await page.getByRole('button', { name: /^Remove Kodak Gold 200/ }).click()
  await page.getByRole('button', { name: 'Add Fujifilm C200' }).click()
  await expect(page.getByRole('img', { name: /ART 2, C200, selected/ })).toBeVisible()
  await page.getByRole('button', { name: 'Create zip' }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download EPM2Mod-card.zip' }).click()
  expect((await download).suggestedFilename()).toBe('EPM2Mod-card.zip')
  expect(made[0]?.choices).toContain('ART2=c200')
  expect(made[0]?.card).toBeNull()
  await expect(page.getByRole('list', { name: 'Install steps' })).toContainText('Load Looks → Load → OK.')
})

test('makes the zip of EPM2Mod for a broken image stabilizer', async ({ page }) => {
  const made = await fakeServer(page)
  await page.goto('/#token=t0k3n')
  await page.getByRole('radio', { name: /Download a zip/ }).check()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByText('Other options').click()
  await page.getByRole('checkbox', { name: 'Disable IBIS' }).check()
  await page.getByText('Other options: IBIS disabled').click()
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('button', { name: 'Add film simulations' }).click()
  await expect(page.getByText('The zip with EPM2Mod with IBIS disabled is ready.')).toBeVisible()
  expect(made[0]?.no_stabilizer).toBe(true)
  expect(made[0]?.card).toBeNull()
})

test('starts from the look pack on the card, and Keep current leaves it alone', async ({ page }) => {
  const looks = Array.from({ length: 12 }, (_, i) => ({
    film: i === 1 ? 'My LUT' : null,
    choice: i === 0 ? 'portra-400' : i === 1 ? 'own-0123456789ab' : 'olympus',
    record: i === 1 ? Buffer.alloc(1708).toString('base64') : null,
    revision: i === 0 ? 1 : 0,
    newest: i === 0 ? 2 : 0,
  }))
  const made = await fakeServer(page, looks)
  await page.goto('/#token=t0k3n')
  await page.getByRole('button', { name: 'Next' }).click()
  await page.getByRole('button', { name: 'Next' }).click()
  await expect(page.getByRole('region', { name: 'On your SD card' })).toContainText('v1 → v2')
  await page.screenshot({ path: 'test-results/update-film-simulations.png', fullPage: true })
  await page.getByRole('button', { name: 'edit this list' }).click()
  await expect(page.getByRole('button', { name: 'Move ART 2, My LUT' })).toBeVisible()
  await page.getByRole('button', { name: 'Back' }).click()
  await page.getByRole('button', { name: 'Keep current' }).click()
  await expect(page.getByRole('heading', { name: 'Install on the camera' })).toBeVisible()
  expect(made[0]?.choices).toEqual([])
  // a reload comes back to the steps
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Install on the camera' })).toBeVisible()
})

// Each flash step at a desktop and a phone width, for review: test-results/flash-steps/WIDTH-N.png. The drawings are
// at rest (reduced motion), the state a screenshot can show.
for (const width of [1280, 390]) {
  test(`shows the flash steps one at a time at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await fakeServer(page)
    await page.goto('/#token=t0k3n')
    await page.getByRole('button', { name: 'Next' }).click()
    await page.getByRole('button', { name: 'Next' }).click()
    await page.getByRole('button', { name: 'Add film simulations' }).click()
    const carousel = page.getByRole('region', { name: 'Flash steps' })
    await expect(carousel).toBeVisible()
    const dots = carousel.getByRole('button', { name: /^Slide \d+:/ })
    const count = await dots.count()
    expect(count).toBe(5)
    for (let i = 0; i < count; i++) {
      await dots.nth(i).click()
      await expect(dots.nth(i)).toHaveAttribute('aria-current', 'step')
      await expect(carousel.getByRole('img')).toBeVisible()
      // the carousel ends inside the right edge of a phone
      const box = await carousel.boundingBox()
      expect((box?.x ?? 0) + (box?.width ?? Infinity)).toBeLessThanOrEqual(width)
      await page.mouse.move(0, 0)
      await page.screenshot({ path: `test-results/flash-steps/${String(width)}-${String(i + 1)}.png`, fullPage: true })
    }
    await page.keyboard.press('ArrowLeft')
    await expect(dots.nth(count - 2)).toHaveAttribute('aria-current', 'step')
  })
}
