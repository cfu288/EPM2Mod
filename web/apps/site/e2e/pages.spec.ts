import { expect, test } from '@playwright/test'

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
  await expect(page.getByRole('button', { name: 'Generate film simulation from LUT' })).toBeVisible()
  expect(loaded.some((url) => url.includes('LutSection'))).toBe(true)
  expect(loaded.some((url) => url.includes('LookPack'))).toBe(false)
})

test('making a film simulation from a LUT says when the site cannot', async ({ page }) => {
  await page.route('**/lut/firmware-tables.json', (route) => route.fulfill({ status: 404 }))
  await page.goto('./films')
  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  await expect(page.getByRole('alert')).toHaveText('You cannot create film simulations from LUTs on this site.')
  await expect(page.getByRole('button', { name: 'Generate film simulation from LUT' })).toBeDisabled()
})

test('a film simulation saved from a LUT reaches the look pack builder through storage, in every tab', async ({
  page,
  context,
  request,
}) => {
  // the camera's stock tables are not committed: this runs only where export_lut_model.py has written them
  test.skip(
    !(await request.get('./lut/firmware-tables.json')).ok(),
    'no firmware tables (web/scripts/export_lut_model.py)',
  )
  test.setTimeout(240_000)
  const openBuilder = async (tab: typeof page) => {
    await tab.getByRole('button', { name: 'Choose film simulations' }).click()
    return tab.getByRole('region', { name: 'More film simulations' })
  }
  await page.goto('./films')
  const library = await openBuilder(page)
  const other = await context.newPage()
  await other.goto('./films')
  const otherLibrary = await openBuilder(other)

  await page.getByRole('button', { name: 'Create from a LUT' }).click()
  const rows = ['0 0 0', '1 0 0', '0 1 0', '1 1 0', '0 0 1', '1 0 1', '0 1 1', '1 1 1']
  await page.locator('input[type=file]').setInputFiles({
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

  // no reload: the builder in this tab and in the other tab list it last, marked Custom
  await expect(library.getByRole('listitem').last()).toContainText('PlainCustom')
  await expect(otherLibrary.getByRole('listitem').last()).toContainText('PlainCustom')
  // it fills an ART row like any other film simulation
  await page.getByRole('button', { name: /^Remove .* from ART 12$/ }).click()
  await library.getByRole('button', { name: 'Add Plain' }).click()
  await expect(page.getByRole('button', { name: 'Move ART 12, Plain' })).toBeVisible()

  // deleted in the LUT section: gone from both builders, and its row is empty
  page.once('dialog', (dialog) => void dialog.accept())
  await page.getByRole('button', { name: 'Delete Plain' }).click()
  await expect(page.getByRole('button', { name: 'Move ART 12, empty' })).toBeVisible()
  await expect(library.getByText('Plain', { exact: true })).toHaveCount(0)
  await expect(otherLibrary.getByText('Plain', { exact: true })).toHaveCount(0)
})
