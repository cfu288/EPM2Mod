import { existsSync, readFileSync } from 'node:fs'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

test('every page loads from its own URL', async ({ page }) => {
  for (const [path, heading] of [
    ['./', 'EPM2Mod'],
    ['./features', 'Features'],
    ['./films', 'Film Simulations'],
    ['./install', 'Install'],
  ] as const) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(heading)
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
  await expect(page.getByText('Nothing is uploaded.')).toBeVisible()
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
  test.skip(!existsSync(FIRMWARE), 'no firmware file on this computer (uv run epm2mod fetch-stock)')
  const sent: string[] = []
  page.on('request', (request) => {
    if (request.method() !== 'GET' || request.postData() !== null) sent.push(`${request.method()} ${request.url()}`)
  })
  await openLutSection(page)
  await page.locator('input[type=file]').setInputFiles(FIRMWARE)
  await expect(page.getByRole('status')).toHaveText('Firmware file read. You do not need it again in this browser.')
  await expect(page.getByText('Drop a .cube file here or choose one.')).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  await expect(page.getByText('Drop a .cube file here or choose one.')).toBeVisible()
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
  // a developer's tables file, when there is one, or the firmware file
  const tables = (await hasFirmwareTables(page.request)) || existsSync(FIRMWARE)
  test.skip(!tables, 'no firmware tables and no firmware file on this computer')
  await page.goto('./films')
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  const firmware = page.getByText('Drop E1019999.BIN here or choose it.')
  await expect(firmware.or(page.getByText('Drop a .cube file here or choose one.'))).toBeVisible()
  if (await firmware.isVisible()) await page.locator('input[type=file]').setInputFiles(FIRMWARE)
  await page
    .locator('input[type=file][accept=".cube"]')
    .setInputFiles({ name: 'saved.cube', mimeType: 'text/plain', buffer: Buffer.from('<!DOCTYPE html><html></html>') })
  await expect(page.getByRole('alert')).toHaveText('saved.cube is a web page. Download the .cube file itself.')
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
      films: { record: string }[]
    }
  ).films[0]?.record,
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
  await page.locator('input[type=file][accept=".cube"]').setInputFiles({
    name: 'Plain.cube',
    mimeType: 'text/plain',
    buffer: Buffer.from(`LUT_3D_SIZE 2\n${rows.join('\n')}\n`),
  })
  await page.getByRole('button', { name: 'Generate film simulation from LUT' }).click()
  await expect(page.getByText('Show the numbers')).toBeVisible({ timeout: 200_000 })
  await expect(page.getByRole('listitem').filter({ hasText: 'Skin tones' })).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Generate film simulation from LUT' })).toBeDisabled()
  await page.getByText('Show the numbers').click()
  await expect(page.getByRole('cell', { name: 'All colors', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Save the film simulation' }).click()
  await expect(page.getByRole('heading', { name: 'Saved film simulations' })).toBeVisible()
  await page.getByRole('link', { name: 'Create a Look Pack' }).click()
  await expect(page.getByRole('heading', { name: 'Create a Look Pack' })).toBeInViewport()
  await expect(library.getByRole('listitem').last()).toContainText('PlainCustom')
})
