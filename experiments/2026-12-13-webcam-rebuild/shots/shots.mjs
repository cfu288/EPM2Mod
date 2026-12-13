// Screenshot every state of the Webcam screen at desktop and phone width: node shots.mjs PORT OUTDIR
import { chromium } from "playwright";
const [port, out] = process.argv.slice(2);
const base = `http://127.0.0.1:${port}`;
const states = [
  ["idle", ""],
  ["starting", ""],
  ["streaming", ""],
  ["waiting", ""],
  [
    "error",
    "the camera has no card it can use (none, full or locked) (media state 0x1001): switch the camera off, put in a card with free space, switch it on, and choose MTP if it asks. The camera needs a card to stream, though the webcam saves nothing to it",
  ],
];
const browser = await chromium.launch();
for (const [name, width, height] of [
  ["desktop", 1280, 900],
  ["phone", 390, 844],
]) {
  const page = await browser.newPage({ viewport: { width, height } });
  const set = (status, error = "") =>
    page.request.post(`${base}/state`, {
      data: { status, error },
      headers: { Host: `127.0.0.1:${port}` },
    });
  // a copy that cannot drive a camera shows no webcam on the first screen
  await set("unavailable", "this folder cannot drive a camera over USB");
  await page.goto(`${base}/#token=shots`);
  await page.waitForTimeout(1000);
  await page.screenshot({
    path: `${out}/installer-start-unavailable-${name}.png`,
    fullPage: true,
  });
  await set("idle");
  await page.reload(); // the same address with a new hash would not load the page again
  await page.waitForTimeout(1000);
  await page.screenshot({
    path: `${out}/installer-start-${name}.png`,
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Use the camera as a webcam" })
    .click();
  for (const [status, error] of states) {
    await set(status, error);
    await page.waitForTimeout(1500);
    await page.screenshot({
      path: `${out}/webcam-${status}-${name}.png`,
      fullPage: true,
    });
  }
  await page.close();
}
await browser.close();
