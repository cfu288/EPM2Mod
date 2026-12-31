import { existsSync, readFileSync } from 'node:fs'
import { crc32, deflateSync } from 'node:zlib'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

test('every page loads from its own URL', async ({ page }) => {
  for (const [path, heading] of [
    ['./', 'EPM2Mod'],
    ['./features', 'Features'],
    ['./films', 'Film Simulations'],
    ['./install', 'Install'],
    ['./docs', 'Docs'],
    ['./docs/guide/webcam', 'Webcam'],
    ['./docs/dev/feasibility', 'Feasibility and real limits'],
  ] as const) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(heading)
  }
})

test('an old Docs address opens the section where its content is now', async ({ page }) => {
  for (const [old, now, heading] of [
    ['dev/camera-shell', 'reference/camera-shell', 'Camera shell reference'],
    ['dev/camera-shell#camera-flash', 'dev/commands-camera#camera-flash', 'camera flash'],
    ['dev/camera-shell#safety', 'reference/camera-shell#safety', 'Safety'],
    ['reference/camera-api', 'reference/camera-shell', 'Camera shell reference'],
    ['reference/camera-api#first-example', 'dev/camera-automation#read-your-first-setting', 'Read your first setting'],
    ['dev/recipes#two-routes', 'dev/camera-automation#choose-a-tool', 'Choose a tool'],
  ] as const) {
    await page.goto('about:blank') // so that each address loads the site anew, as a link from another site does
    await page.goto(`./docs/${old}`)
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeInViewport()
    expect(page.url()).toMatch(new RegExp(`/EPM2Mod/docs/${now}$`))
  }
})

test('Back does not return to an old Docs address', async ({ page }) => {
  await page.goto('./features')
  await page.goto('./docs/dev/camera-shell#camera-flash')
  await expect(page).toHaveURL(/commands-camera#camera-flash$/)
  await page.goBack()
  await expect(page).toHaveURL(/features$/)
})

test('without JavaScript an old Docs address links to the new page', async ({ browser }) => {
  const page = await (await browser.newContext({ javaScriptEnabled: false })).newPage()
  await page.goto('http://localhost:4319/EPM2Mod/docs/dev/camera-shell.html')
  await expect(page.getByRole('link', { name: 'reference/camera-shell' })).toHaveAttribute(
    'href',
    /blob\/main\/docs\/reference\/camera-shell\.md$/,
  )
})

test('the Install page shows the flash steps one at a time, with screenshots for review', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('./install')
    const carousel = page.getByRole('region', { name: 'Flash steps' })
    await carousel.getByRole('button', { name: 'Next slide' }).click()
    await expect(carousel.getByRole('img')).toHaveAccessibleName(/ON\/OFF on the top/)
    await page.mouse.move(0, 0)
    await page.mouse.wheel(0, -10000)
    await page.screenshot({ path: `test-results/flash-steps/install-${String(width)}.png`, fullPage: true })
  }
})

test('the film carousel shows a loaded photo and follows the arrow keys', async ({ page }) => {
  await page.goto('./films')
  const carousel = page.getByRole('region', { name: 'Film simulation comparison' })
  const photo = carousel.getByRole('img', { name: 'Scene 1 in Portra 400' })
  await expect(photo).toHaveJSProperty('complete', true)
  await expect(photo).not.toHaveJSProperty('naturalWidth', 0)
  await carousel.getByRole('button', { name: 'Portra 400', exact: true }).focus()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('ArrowDown')
  await expect(carousel.getByRole('img', { name: 'Scene 2 in Gold 200' })).toBeVisible()
})

test('the Films page loads neither tool until it is opened', async ({ page }) => {
  const loaded: string[] = []
  page.on('request', (request) => loaded.push(request.url()))
  await page.goto('./films')
  await expect(page.getByRole('button', { name: 'Create from a LUT' })).toBeVisible()
  await page.waitForLoadState('networkidle')
  const tools = /LookPack|LutSection|worker|firmware-tables/
  expect(loaded.filter((url) => tools.test(url))).toEqual([])
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  await expect(page.getByText(/^Drop .* here or choose/)).toBeVisible()
  expect(loaded.some((url) => url.includes('LutSection'))).toBe(true)
  expect(loaded.some((url) => url.includes('LookPack'))).toBe(false)
})

/** Olympus's firmware file, which is never committed: on a computer that is set up, `epm2mod` keeps it here. */
const FIRMWARE = '../../../firmware/stock/E-PM2/OLY_E_101_1600_0000_0000.BIN'

/** Open the LUT section as a visitor of the public site finds it: with no tables file, and nothing stored. */
async function openLutSection(page: Page) {
  await page.route('**/lut/firmware-tables.json', (route) => route.fulfill({ status: 404 }))
  await page.goto('./films')
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  await expect(page.getByText('Drop E1019999.BIN here or choose it.')).toBeVisible()
}

test('making a film simulation from a LUT asks for the firmware file first, and says when a file is not it', async ({
  page,
}) => {
  await openLutSection(page)
  await expect(page.getByText('Your file stays in your browser and is never uploaded.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'installer' })).toHaveAttribute('href', /\/install$/)
  await expect(page.getByRole('button', { name: 'Generate film simulation from LUT' })).toHaveCount(0)
  await page
    .locator('input[type=file]')
    .setInputFiles({ name: 'EPM2LOOK.BIN', mimeType: 'application/octet-stream', buffer: Buffer.alloc(20_528, 7) })
  await expect(page.getByRole('alert')).toHaveText(
    'EPM2LOOK.BIN is not the firmware file. Choose E1019999.BIN from the DCOLYMP folder of your SD card.',
  )
})

test('the firmware file is read in the page, sent nowhere, and remembered', async ({ page }) => {
  test.skip(!existsSync(FIRMWARE), 'no firmware file on this computer (uv run epm2mod repo fetch-stock)')
  const sent: string[] = []
  page.on('request', (request) => {
    if (request.method() !== 'GET' || request.postData() !== null) sent.push(`${request.method()} ${request.url()}`)
  })
  await openLutSection(page)
  await page.locator('input[type=file]').setInputFiles(FIRMWARE)
  await expect(page.getByRole('status')).toHaveText('Firmware file read. You do not need it again in this browser.')
  await expect(page.getByText('Drop a .cube or HaldCLUT .png file here or choose one.')).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  await expect(page.getByText('Drop a .cube or HaldCLUT .png file here or choose one.')).toBeVisible()
  await expect(page.getByText('Drop E1019999.BIN here or choose it.')).toHaveCount(0)
  expect(sent).toEqual([])
})

// EPM2MOD_FIRMWARE_FILES lists more files to read, separated by ':': EPM2Mod's card file of each build and variant.
const firmwareFiles = [FIRMWARE, ...(process.env.EPM2MOD_FIRMWARE_FILES ?? '').split(':')].filter((path) =>
  existsSync(path),
)
for (const path of firmwareFiles)
  test(`the page accepts ${path}`, async ({ page }) => {
    await openLutSection(page)
    await page.locator('input[type=file]').setInputFiles(path)
    await expect(page.getByRole('status')).toContainText('Firmware file read.')
  })

test('a file that is not a LUT is refused with what to do', async ({ page }) => {
  test.skip(!(await hasFirmwareTables(page.request)) && !existsSync(FIRMWARE), 'no tables and no firmware file here')
  const cube = await openLutSectionReady(page)
  await cube.setInputFiles({
    name: 'saved.cube',
    mimeType: 'text/plain',
    buffer: Buffer.from('<!DOCTYPE html><html></html>'),
  })
  await expect(page.getByRole('alert')).toHaveText('saved.cube is a web page. Download the .cube file itself.')
})

/** Open the LUT section with the tables there: a developer's tables file, or else the firmware file. */
async function openLutSectionReady(page: Page) {
  await page.goto('./films')
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  const firmware = page.getByText('Drop E1019999.BIN here or choose it.')
  await expect(firmware.or(page.getByText('Drop a .cube or HaldCLUT .png file here or choose one.'))).toBeVisible()
  if (await firmware.isVisible()) await page.locator('input[type=file]').setInputFiles(FIRMWARE)
  return page.locator('input[type=file][accept=".cube,.png"]')
}

/** A made-up 1-D LUT that maps every gray through `curve`. */
const grayLut = (curve: (v: number) => number) =>
  Buffer.from(
    `LUT_1D_SIZE 33\n${Array.from({ length: 33 }, (_, i) =>
      Array(3)
        .fill(curve(i / 32).toFixed(5))
        .join(' '),
    ).join('\n')}\n`,
  )

test('a LUT for linear pictures is refused, and a Display P3 file gets a note', async ({ page }) => {
  test.skip(!(await hasFirmwareTables(page.request)) && !existsSync(FIRMWARE), 'no tables and no firmware file here')
  const cube = await openLutSectionReady(page)
  const generate = page.getByRole('button', { name: 'Generate film simulation from LUT' })
  // the gray curve of a LUT for linear pictures, under a file name of github.com/abpy/FujifilmCameraProfiles
  await cube.setInputFiles({
    name: 'nostalgic neg_sRGB.cube',
    mimeType: 'text/plain',
    buffer: grayLut((v) => v ** 0.55),
  })
  await expect(page.getByRole('alert')).toHaveText(
    'nostalgic neg_sRGB.cube is made for pictures with a linear tone curve (FujifilmCameraProfiles), not for finished pictures, so the result would be wrong. Choose Provia to Nostalgic Neg sRGB.cube from the folder "provia conversion luts" instead.',
  )
  await expect(generate).toBeDisabled()
  await cube.setInputFiles({
    name: 'Provia to Nostalgic Neg DisplayP3.cube',
    mimeType: 'text/plain',
    buffer: grayLut((v) => v),
  })
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(page.getByText('is made for Display P3 screens.')).toBeVisible()
  await expect(generate).toBeEnabled()
})

/** One chunk of a PNG file. */
function chunk(type: string, data: Buffer) {
  const body = Buffer.concat([Buffer.from(type, 'latin1'), data])
  const length = Buffer.alloc(4)
  length.writeUInt32BE(data.length)
  const crc = Buffer.alloc(4)
  crc.writeUInt32BE(crc32(body))
  return Buffer.concat([length, body, crc])
}

/** A PNG file of an 8-bit RGB picture; `pixel` gives the color of the i-th pixel, row by row. */
function png(width: number, height: number, pixel: (i: number) => number[]) {
  const rows = Array.from({ length: height }, (_, y) =>
    Buffer.from([0, ...Array.from({ length: width }, (_, x) => pixel(y * width + x)).flat()]),
  )
  const header = Buffer.alloc(13)
  header.writeUInt32BE(width, 0)
  header.writeUInt32BE(height, 4)
  header.set([8, 2, 0, 0, 0], 8)
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(Buffer.concat(rows))),
    chunk('IEND', Buffer.alloc(0)),
  ])
}

/** A HaldCLUT of level 4 (64 × 64 pixels) that maps each channel through `curve`. */
const grayHald = (curve: (v: number) => number) =>
  png(64, 64, (i) => [i % 16, Math.floor(i / 16) % 16, Math.floor(i / 256)].map((n) => Math.round(255 * curve(n / 15))))

test('a HaldCLUT picture is read in the browser; one for linear pictures and a picture of the wrong size are refused', async ({
  page,
}) => {
  // made-up tables: reading a file needs no firmware, so the test runs in CI too
  await page.route('**/lut/firmware-tables.json', (route) => route.fulfill({ json: SYNTHETIC_TABLES }))
  const lut = await openLutSectionReady(page)
  const generate = page.getByRole('button', { name: 'Generate film simulation from LUT' })
  // the gray curve of Kodak Portra 400 2 of the RawTherapee Film Simulation Collection: middle gray to 0.62
  await lut.setInputFiles({ name: 'Bright Look.png', mimeType: 'image/png', buffer: grayHald((v) => v ** 0.69) })
  await expect(page.getByText('Bright Look.png')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(generate).toBeEnabled()
  // a high-contrast look has the grays of a LUT for log footage: a note, and the reader can fit it
  const contrast = (v: number) => Math.min(Math.max((v - 0.15) / 0.5, 0), 1)
  await lut.setInputFiles({ name: 'High Contrast.png', mimeType: 'image/png', buffer: grayHald(contrast) })
  await expect(
    page.getByText(
      'High Contrast.png may be made for log footage. If it is, the result will be wrong. Choose the sRGB file if there is one.',
    ),
  ).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(generate).toBeEnabled()
  await lut.setInputFiles({ name: 'provia_sRGB.png', mimeType: 'image/png', buffer: grayHald((v) => v ** 0.55) })
  await expect(page.getByRole('alert')).toHaveText(
    'provia_sRGB.png is made for pictures with a linear tone curve (FujifilmCameraProfiles), not for finished pictures, so the result would be wrong.',
  )
  await expect(generate).toBeDisabled()
  // the reader knows better: the button under the refusal fits it anyway
  await page.getByRole('button', { name: 'It is made for finished pictures: fit it anyway' }).click()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect(generate).toBeEnabled()
  await lut.setInputFiles({ name: 'photo.png', mimeType: 'image/png', buffer: png(10, 10, () => [128, 128, 128]) })
  await expect(page.getByRole('alert')).toHaveText(
    'photo.png is not a HaldCLUT. Choose a HaldCLUT .png file (a square picture, such as 512 or 1728 pixels wide) or a .cube file.',
  )
})

test('a .cube file dropped on the drop zone is taken', async ({ page }) => {
  test.skip(!(await hasFirmwareTables(page.request)) && !existsSync(FIRMWARE), 'no tables and no firmware file here')
  await openLutSectionReady(page)
  // browser code as a string: this project has no DOM types
  const data = await page.evaluateHandle(`(() => {
    const data = new DataTransfer()
    data.items.add(new File(['LUT_1D_SIZE 2\\n0 0 0\\n1 1 1\\n'], 'Provia to Dropped sRGB.cube', { type: 'text/plain' }))
    return data
  })()`)
  const zone = page.locator('label', { hasText: 'Drop a .cube or HaldCLUT .png file here or choose one.' })
  await zone.dispatchEvent('dragover', { dataTransfer: data })
  await zone.dispatchEvent('drop', { dataTransfer: data })
  await expect(page.getByText('Provia to Dropped sRGB.cube')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Generate film simulation from LUT' })).toBeEnabled()
})

/** Whether this site has the camera's stock tables (a developer's local file, never committed). A missing file
 * comes back as the page's HTML with status 200, so the test reads it as JSON. */
async function hasFirmwareTables(request: APIRequestContext) {
  try {
    const tables = (await (await request.get('./lut/firmware-tables.json')).json()) as { base?: unknown }
    return Array.isArray(tables.base)
  } catch {
    return false
  }
}

const openBuilder = async (tab: Page) => {
  await tab.getByRole('button', { name: 'Choose film simulations' }).click()
  return tab.getByRole('region', { name: 'More film simulations' })
}

/** A custom look as the LUT section stores it (lib/customLooks.ts), with the look record of a catalogue film. */
const FIXTURE = {
  id: 'e2e-1',
  name: 'Plain',
  record: (
    JSON.parse(readFileSync(new URL('../../../../data/films/film-records.json', import.meta.url), 'utf8')) as {
      films: { records: string[] }[]
    }
  ).films[0]?.records[0],
  source: 'Plain.cube',
  date: '2026-12-01T00:00:00.000Z',
}

/**
 * Browser code (a string: this project has no DOM types) that stores a look in IndexedDB "epm2mod", store
 * "custom-looks", as lib/customLooks.ts does, and posts on its BroadcastChannel.
 */
const SEED = `async (look) => {
  const db = await new Promise((resolve, reject) => {
    const open = indexedDB.open('epm2mod', 1)
    open.onupgradeneeded = () => open.result.createObjectStore('custom-looks', { keyPath: 'id' })
    open.onsuccess = () => resolve(open.result)
    open.onerror = () => reject(open.error)
  })
  const record = Uint8Array.from(atob(look.record), (c) => c.charCodeAt(0))
  await new Promise((resolve, reject) => {
    const put = db.transaction('custom-looks', 'readwrite').objectStore('custom-looks')
      .put({ ...look, record, summary: { grade: 'close', groups: [] } })
    put.onsuccess = () => resolve()
    put.onerror = () => reject(put.error)
  })
  new BroadcastChannel('epm2mod-custom-looks').postMessage('changed')
}`

test('a custom look in storage reaches the look pack builder, in every tab, and its deletion too', async ({
  page,
  context,
}) => {
  await page.goto('./films')
  const library = await openBuilder(page)
  const other = await context.newPage()
  await other.goto('./films')
  const otherLibrary = await openBuilder(other)

  // store it as the LUT section does, then send the change message the tabs listen for
  await page.evaluate(`(${SEED})(${JSON.stringify(FIXTURE)})`)

  // no reload: both builders list it last, marked Custom
  await expect(library.getByRole('listitem').last()).toContainText('PlainCustom')
  await expect(otherLibrary.getByRole('listitem').last()).toContainText('PlainCustom')
  // it fills an ART row like any other film simulation
  await page.getByRole('button', { name: /^Remove .* from ART 12$/ }).click()
  await library.getByRole('button', { name: 'Add Plain' }).click()
  await expect(page.getByRole('button', { name: 'Move ART 12, Plain' })).toBeVisible()

  // deleted in the LUT section's saved list: gone from both builders, and its row has its Olympus art filter again
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  page.once('dialog', (dialog) => void dialog.accept())
  await page.getByRole('button', { name: 'Delete Plain' }).click()
  await expect(page.getByRole('button', { name: 'Move ART 12, Watercolor' })).toBeVisible()
  await expect(library.getByText('Plain', { exact: true })).toHaveCount(0)
  await expect(otherLibrary.getByText('Plain', { exact: true })).toHaveCount(0)
})

test('a LUT is fitted, scored and saved, and the builder lists it', async ({ page, request }) => {
  const local = await hasFirmwareTables(request)
  test.skip(!local && !existsSync(FIRMWARE), 'no firmware tables and no firmware file on this computer')
  test.setTimeout(240_000)
  await page.goto('./films')
  const library = await openBuilder(page)
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  if (!local) await page.locator('input[type=file]').setInputFiles(FIRMWARE)
  const rows = ['0 0 0', '1 0 0', '0 1 0', '1 1 0', '0 0 1', '1 0 1', '0 1 1', '1 1 1']
  await page.locator('input[type=file][accept=".cube,.png"]').setInputFiles({
    name: 'Plain.cube',
    mimeType: 'text/plain',
    buffer: Buffer.from(`LUT_3D_SIZE 2\n${rows.join('\n')}\n`),
  })
  await page.getByRole('button', { name: 'Generate film simulation from LUT' }).click()
  // the progress bar moves while the fit runs
  const progress = page.getByRole('progressbar')
  await expect.poll(() => progress.getAttribute('value'), { timeout: 60_000 }).not.toBe('0')
  const early = Number(await progress.getAttribute('value'))
  await expect
    .poll(async () => Number(await progress.getAttribute('value')), { timeout: 60_000 })
    .toBeGreaterThan(early)
  await expect(page.getByText('Show the numbers')).toBeVisible({ timeout: 200_000 })
  await expect(page.getByRole('listitem').filter({ hasText: 'Skin tones' })).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Generate film simulation from LUT' })).toBeDisabled()
  await page.getByText('Show the numbers').click()
  await expect(page.getByRole('cell', { name: 'All colors', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Save the film simulation' }).click()
  await expect(page.getByRole('heading', { name: 'Saved film simulations' })).toBeVisible()
  await expect(library.getByRole('listitem').last()).toContainText('PlainCustom')
  // the saved row leads to the builder, which asks for the ART entry and puts the film simulation in place of its film
  await page.getByRole('button', { name: 'Add Plain to look pack' }).click()
  const entry = page.getByLabel('Choose the ART entry for Plain. It replaces what the entry holds.')
  await expect(entry).toBeFocused()
  await expect(entry).toBeInViewport()
  await expect(page.getByRole('button', { name: 'Add to entry' })).toBeDisabled()
  await entry.selectOption({ index: 5 })
  await page.getByRole('button', { name: 'Add to entry' }).click()
  await expect(
    page.getByRole('status').filter({ hasText: 'Plain is in ART 5. Now download the look pack.' }),
  ).toBeVisible()
  await expect(page.getByRole('button', { name: 'Move ART 5, Plain' })).toBeVisible()
  // a full menu: Add puts another film simulation in place of the selected row's
  await page.getByRole('button', { name: /^Move ART 2, / }).click()
  await library
    .getByRole('button', { name: /^Add .+ to ART 2$/ })
    .first()
    .click()
  await expect(page.getByRole('button', { name: 'Move ART 5, Plain' })).toBeVisible()
})

/** Made-up tone tables in place of the camera's (as packages/ui/src/test/lutTables.ts): the fit runs without Olympus's firmware. */
const SYNTHETIC_TABLES = {
  base: Array.from({ length: 256 }, (_, i) => Math.round(1023 * (i / 255) ** (1 / 2.2))),
  identity: Array.from({ length: 256 }, (_, i) => 4 * i),
  regions: Array<number>(1514).fill(0),
}

test('with made-up tone tables a wrong LUT is refused, and a LUT is fitted, saved and put in an ART entry', async ({
  page,
}) => {
  test.setTimeout(600_000)
  // the developer's tables file is the seam: the page reads it before it asks for a firmware file
  await page.route('**/lut/firmware-tables.json', (route) => route.fulfill({ json: SYNTHETIC_TABLES }))
  await page.goto('./films')
  const library = await openBuilder(page)
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  const cube = page.locator('input[type=file][accept=".cube,.png"]')
  const generate = page.getByRole('button', { name: 'Generate film simulation from LUT' })
  await cube.setInputFiles({ name: 'velvia_sRGB.cube', mimeType: 'text/plain', buffer: grayLut((v) => v ** 0.55) })
  await expect(page.getByRole('alert')).toHaveText(
    'velvia_sRGB.cube is made for pictures with a linear tone curve (FujifilmCameraProfiles), not for finished pictures, so the result would be wrong.',
  )
  await expect(generate).toBeDisabled()
  const rows = ['0 0 0', '1 0 0', '0 1 0', '1 1 0', '0 0 1', '1 0 1', '0 1 1', '1 1 1']
  await cube.setInputFiles({
    name: 'Plain.cube',
    mimeType: 'text/plain',
    buffer: Buffer.from(`LUT_3D_SIZE 2\n${rows.join('\n')}\n`),
  })
  await expect(page.getByRole('alert')).toHaveCount(0)
  await generate.click()
  // the progress bar moves while the fit runs
  const progress = page.getByRole('progressbar')
  await expect.poll(() => progress.getAttribute('value'), { timeout: 120_000 }).not.toBe('0')
  const early = Number(await progress.getAttribute('value'))
  await expect
    .poll(async () => Number(await progress.getAttribute('value')), { timeout: 120_000 })
    .toBeGreaterThan(early)
  await expect(page.getByText('Show the numbers')).toBeVisible({ timeout: 500_000 })
  await expect(progress).toHaveCount(0)
  await expect(page.getByRole('listitem').filter({ hasText: 'Skin tones' })).toHaveCount(1)
  await expect(generate).toBeDisabled()
  await page.getByRole('button', { name: 'Save the film simulation' }).click()
  await expect(page.getByRole('heading', { name: 'Saved film simulations' })).toBeVisible()
  await expect(page.getByText('Show the numbers')).toHaveCount(0)
  await expect(library.getByRole('listitem').last()).toContainText('PlainCustom')
  // the saved row leads to the builder, which asks for the ART entry and puts the film simulation in place of its film
  await page.getByRole('button', { name: 'Add Plain to look pack' }).click()
  const entry = page.getByLabel('Choose the ART entry for Plain. It replaces what the entry holds.')
  await expect(entry).toBeFocused()
  await expect(page.getByRole('button', { name: 'Add to entry' })).toBeDisabled()
  await entry.selectOption({ index: 5 })
  await page.getByRole('button', { name: 'Add to entry' }).click()
  await expect(
    page.getByRole('status').filter({ hasText: 'Plain is in ART 5. Now download the look pack.' }),
  ).toBeVisible()
  await expect(page.getByRole('button', { name: 'Move ART 5, Plain' })).toBeVisible()
})
