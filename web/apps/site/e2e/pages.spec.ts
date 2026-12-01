import { expect, test } from '@playwright/test'

test('every page loads from its own URL', async ({ page }) => {
  for (const [path, heading] of [
    ['./', 'EPM2Mod'],
    ['./features', 'Features'],
    ['./films', 'Film Simulations'],
    ['./lut', 'Bring Your Own LUT'],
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

test('the LUT page says when the camera data is missing', async ({ page }) => {
  await page.route('**/lut/firmware-tables.json', (route) => route.fulfill({ status: 404 }))
  await page.goto('./lut')
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Bring Your Own LUT')
  await expect(page.getByRole('alert')).toContainText('needs a data file that is not on this site yet')
  await expect(page.getByRole('button', { name: 'Fit to the camera' })).toBeDisabled()
})

test('a LUT is fitted, scored and put into a look pack', async ({ page, request }) => {
  // the camera's stock tables are not committed: this runs only where export_lut_model.py has written them
  test.skip(
    !(await request.get('./lut/firmware-tables.json')).ok(),
    'no firmware tables (web/scripts/export_lut_model.py)',
  )
  test.setTimeout(180_000)
  await page.goto('./films')
  await page.getByRole('link', { name: 'Bring your own LUT' }).click()
  const rows = ['0 0 0', '1 0 0', '0 1 0', '1 1 0', '0 0 1', '1 0 1', '0 1 1', '1 1 1']
  await page.locator('input[type=file]').setInputFiles({
    name: 'Plain.cube',
    mimeType: 'text/plain',
    buffer: Buffer.from(`LUT_3D_SIZE 2\n${rows.join('\n')}\n`),
  })
  await page.getByRole('button', { name: 'Fit to the camera' }).click()
  await expect(page.getByText('Close match')).toBeVisible({ timeout: 150_000 })
  await expect(page.getByRole('cell', { name: 'All test colors' })).toBeVisible()
  await page.getByRole('button', { name: 'Choose its ART entry' }).click()
  await expect(page.getByRole('button', { name: 'Move ART 1, Plain' })).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download EPM2LOOK.BIN' }).click()
  expect((await download).suggestedFilename()).toBe('EPM2LOOK.BIN')
})
