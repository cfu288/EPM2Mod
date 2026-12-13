// Screenshot every state of the Webcam screen at desktop and phone width: node shots.mjs PORT OUTDIR
import { chromium } from 'playwright'
const [port, out] = process.argv.slice(2)
const base = `http://127.0.0.1:${port}`
const states = [
  ['idle', ''],
  ['starting', ''],
  ['streaming', ''],
  ['waiting', ''],
  ['error', 'Put a card in the camera that has free space (media state 0x1001).'],
  ['unavailable', 'this folder cannot drive a camera over USB'],
]
const browser = await chromium.launch()
for (const [name, width, height] of [['desktop', 1280, 900], ['phone', 390, 844]]) {
  const page = await browser.newPage({ viewport: { width, height } })
  await page.goto(`${base}/#token=shots`)
  await page.screenshot({ path: `${out}/installer-start-${name}.png`, fullPage: true })
  await page.getByRole('button', { name: 'Use the camera as a webcam' }).click()
  for (const [status, error] of states) {
    await page.request.post(`${base}/state`, { data: { status, error }, headers: { Host: `127.0.0.1:${port}` } })
    await page.waitForTimeout(1500)
    await page.screenshot({ path: `${out}/webcam-${status}-${name}.png`, fullPage: true })
  }
  await page.close()
}
await browser.close()
