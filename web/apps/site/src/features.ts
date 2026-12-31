/// <reference types="vite/client" />
// the module alone: docs.test.ts loads this file without the browser parts of the package
import { LOAD_LOOKS_PATH } from '@epm2mod/ui/flashSteps'

/** The camera features of the mod: the home page lists them, the features page explains them. */
export interface Feature {
  id: string
  name: string
  /** One sentence: why a user wants it. */
  summary: string
  /** Each step is one action on the camera. */
  steps: string[]
  /** Its guide in the Docs section: the page path under docs/, for example `guide/webcam`. */
  guide: string
  /** Camera screens: the URLs of the guides' screenshots in docs/images/ui/. */
  screens: { src: string; alt: string }[]
}

/** The guides' camera screenshots: the site shows the same files, so there is one copy of each. */
const shots = import.meta.glob<string>('../../../../docs/images/ui/*.png', { eager: true, import: 'default' })

function ui(name: string) {
  const url = shots[`../../../../docs/images/ui/${name}`]
  if (!url) throw new Error(`no screenshot docs/images/ui/${name}`)
  return url
}

export const features: Feature[] = [
  {
    id: 'film-simulations',
    guide: 'guide/film-looks',
    name: 'Film simulations',
    summary: 'Film simulations such as Portra and Ektachrome replace the Olympus art filters.',
    steps: [
      'Install EPM2Mod with the installer. It writes the firmware and the film simulations to the SD card.',
      'If EPM2Mod is already installed, select Film simulations → Next → Write to SD card to change just the look pack.',
      `${LOAD_LOOKS_PATH}.`,
      'Press OK, select Picture Mode, and scroll right past Custom.',
    ],
    screens: [{ src: ui('quick-menu-portra.png'), alt: 'The quick menu with Picture Mode on Portra 400' }],
  },
  {
    id: 'interval-shooting',
    guide: 'guide/interval-shooting',
    name: 'Interval shooting',
    summary: 'Interval shooting takes up to 240 photos for a time-lapse without a remote.',
    steps: [
      'Press MENU, select P on the first screen, and press OK. Set the camera clock.',
      'MENU → SETUP → Shooting Menu 2 → Time Lapse Settings → On. Set the frames and the interval.',
      'For a film simulation, press OK → Picture Mode and pick one.',
      'Press the shutter button to start.',
    ],
    screens: [
      { src: ui('shooting-menu-2.png'), alt: 'Shooting Menu 2 with Time Lapse Settings' },
      { src: ui('time-lapse-settings.png'), alt: 'The Time Lapse Settings screen' },
    ],
  },
  {
    id: 'level-gauge',
    guide: 'guide/level-gauge',
    name: 'Level gauge',
    summary: 'Shows horizontal and vertical tilt bars in live view so you can keep horizons straight.',
    steps: [
      'MENU → SETUP → Custom Menu → D → ▶/Info Settings → LV-Info → Level Gauge. Press RIGHT, choose On, and press OK.',
      'In live view, press INFO until the bars appear.',
      'To calibrate, put the camera flat, then MENU → SETUP → Custom Menu → J. Utility → Level Adjust → Adjust.',
    ],
    screens: [
      { src: ui('level-gauge.png'), alt: 'The level gauge in live view' },
      { src: ui('level-adjust.png'), alt: 'Level Adjust with Adjust selected' },
    ],
  },
  {
    id: 'focus-peaking',
    guide: 'guide/focus-peaking',
    name: 'Focus peaking',
    summary: 'Focus peaking outlines what is in focus so manual focus is easier with any lens.',
    steps: [
      'Set the focus mode to MF: the lines show in live view.',
      'To change the color: MENU → SETUP → Custom Menu → A → Peaking.',
      'To also zoom in when you turn the focus ring: MENU → SETUP → Custom Menu → A → MF Assist → On.',
    ],
    screens: [
      {
        src: ui('peaking-live-view.png'),
        alt: 'Live view in MF on the camera, with red peaking lines around each patch of a color chart',
      },
      { src: ui('peaking-list.png'), alt: 'Custom Menu A with the Peaking list' },
    ],
  },
  {
    id: 'lowest-shutter-speed',
    guide: 'guide/lowest-shutter-speed',
    name: 'Lowest shutter speed',
    summary: 'Lowest shutter speed sets how slow ISO Auto lets the shutter go before it raises the ISO.',
    steps: [
      'Set the shooting mode to P or A, and ISO to Auto.',
      'MENU → SETUP → Custom Menu → E → Lowest S/S Setting.',
      'Press RIGHT, choose a speed with UP/DOWN, and press OK.',
    ],
    screens: [
      { src: ui('lowest-ss-row.png'), alt: 'Custom Menu E with the Lowest S/S Setting row' },
      { src: ui('lowest-ss-list.png'), alt: 'Lowest S/S Setting set to 1/15' },
    ],
  },
  {
    id: 'spot-metering',
    guide: 'guide/spot-metering',
    name: 'Spot metering at the AF point',
    summary: 'Spot metering measures the light at your AF point so an off-center subject is exposed correctly.',
    steps: [
      'MENU → SETUP → Custom Menu → E → Spot Metering.',
      'Select Spot, Spot Hilight or Spot Shadow, press RIGHT, choose On, and press OK.',
      'Set metering to that spot mode, then tap the subject or move a single AF target.',
    ],
    screens: [
      { src: ui('spot-metering-row.png'), alt: 'Custom Menu E with the Spot Metering row' },
      { src: ui('spot-metering-page.png'), alt: 'The Spot Metering page with Spot, Spot Hilight and Spot Shadow' },
    ],
  },
  {
    id: 'light-box',
    guide: 'guide/light-box',
    name: 'Light Box',
    summary: 'Light Box shows two photos side by side so you can compare them.',
    steps: [
      'MENU → SETUP → Custom Menu → D → ▶/Info Settings → ▶ Info → Light Box → On.',
      'In playback, press INFO until two pictures show. RIGHT or LEFT changes the right picture, OK moves it to the left.',
      'Turn the control dial to zoom in on both pictures.',
    ],
    screens: [
      {
        src: ui('light-box-camera.png'),
        alt: 'Light Box on the camera: two photos of a color chart side by side, the right one framed in green',
      },
      { src: ui('light-box-info.png'), alt: 'The ▶ Info list with Light Box set to On' },
    ],
  },
  {
    id: 'art-bkt',
    guide: 'guide/art-bkt',
    name: 'ART BKT in RAW Data Edit',
    summary: 'ART BKT develops one RAW in each film simulation you choose so you can compare them in the camera.',
    steps: [
      'MENU → SETUP → Shooting Menu 2 → Bracketing → ART BKT. Press RIGHT, highlight On without pressing OK, and press RIGHT again.',
      'Set each film simulation you want to On.',
      'In playback, open a RAW photo, press OK, select RAW Data Edit, and press OK. Select ART BKT, press OK, then select Yes and press OK.',
    ],
    screens: [
      { src: ui('art-bkt-rows.png'), alt: 'The ART BKT screen with Portra 400 and Velvia set to On' },
      { src: ui('art-bkt-raw-edit.png'), alt: 'RAW Data Edit with Current, Custom1, Custom2, ART BKT and No' },
    ],
  },
  {
    id: 'raw-edit-sharpness',
    guide: 'guide/raw-edit-sharpness',
    name: 'Sharpness in RAW Data Edit',
    summary: 'Make a RAW you develop in the camera crisper or softer, also with a film simulation.',
    steps: [
      'In playback, open a RAW photo, press OK, select RAW Data Edit, and press OK.',
      'Select Custom1 or Custom2 and press RIGHT. Press DOWN until Sharpness appears, then press LEFT for softer or RIGHT for crisper.',
      'Press OK, select Yes, and press OK.',
    ],
    screens: [
      { src: ui('raw-edit-custom1.png'), alt: 'RAW Data Edit with the cursor on Custom1' },
      { src: ui('raw-edit-sharpness.png'), alt: 'The settings of Custom1 with Sharpness at +1' },
    ],
  },
  {
    id: 'raw-edit-colors',
    guide: 'guide/raw-edit-colors',
    name: 'Color, grain, and halation in RAW Data Edit',
    summary: 'Change one color at a time, and add grain or a red glow, in a RAW you develop in the camera.',
    steps: [
      'In playback, open a RAW photo, press OK, select RAW Data Edit, and press OK.',
      'Select Custom1 or Custom2 and press RIGHT. Press DOWN until a color such as Blue: H0 S0 L0 appears, then press RIGHT or LEFT to choose the color.',
      'Press DOWN for its Hue, Saturation, or Luminance, or further down for Grain or Halation. Press RIGHT or LEFT to set the value.',
      'Press OK, select Yes, and press OK.',
    ],
    screens: [
      { src: ui('raw-edit-color.png'), alt: 'The settings of Custom1 with blue selected: H+3 S0 L-4' },
      { src: ui('raw-edit-grain.png'), alt: 'The settings of Custom1 with Grain at +2' },
    ],
  },
  {
    id: 'snap-focus',
    guide: 'guide/snap-focus',
    name: 'Snap focus',
    summary:
      'Snap focus sets the lens to a distance you choose in advance with one press of Fn, so you shoot without waiting for AF.',
    steps: [
      'MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function → Preset MF.',
      'To change the distance (2m by default): MENU → SETUP → Custom Menu → A. AF/MF → Preset MF distance.',
      'Press Fn to focus at the preset distance in MF. Press Fn again to return to your previous AF mode.',
    ],
    screens: [
      { src: ui('preset-mf-fn-function.png'), alt: 'The Fn Function picker at Preset MF with its help text' },
      { src: ui('preset-mf-live-view.png'), alt: 'Live view in MF with PreMF 2m 1.7-2.5m at the top left' },
    ],
  },
  {
    id: 'mysets',
    guide: 'guide/mysets',
    name: 'Mysets on Fn and the top menu',
    summary:
      'Switch to a saved Myset with one press of Fn, step through all your saved Mysets with Fn, or choose one on the top menu in place of iAUTO.',
    steps: [
      'Set the camera the way you want it. Then MENU → SETUP → Shooting Menu 1 → Reset/Myset → Myset1 → Set.',
      'MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function → Myset1.',
      'Press Fn to switch to Myset1. Press Fn again to go back.',
      'To step through all your saved Mysets, set Fn Function to Myset Cycle instead. Each press of Fn goes to the next one.',
      'For the top menu: MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO → On.',
    ],
    screens: [
      { src: ui('myset-top-menu-camera.png'), alt: "The camera's top menu with My1 to My4 where iAUTO was" },
      { src: ui('myset-fn-function.png'), alt: 'The Fn Function picker at Myset1 with its help text' },
    ],
  },
  {
    id: 'mysets-by-lens',
    guide: 'guide/mysets-by-lens',
    name: 'Mysets by Lens',
    summary: 'Link a lens to a Myset so your settings for that lens switch on when you attach it.',
    steps: [
      'Attach the lens and save your settings in a Myset.',
      'MENU → SETUP → Shooting Menu 1 → Reset/Myset. Select that Myset, press RIGHT, select Link Lens, and press OK.',
      'In P, A, S, or M, attach the lens to switch to its Myset.',
    ],
    screens: [
      { src: ui('myset-link-lens.png'), alt: 'The Myset1 page at Link Lens with its help text' },
      { src: ui('myset-lens-list.png'), alt: 'Reset/Myset with Myset1 reading Set 17mm and Mysets by Lens On' },
    ],
  },
  {
    id: 'disable-ibis',
    guide: 'guide/disable-ibis',
    name: 'Disable IBIS',
    summary:
      'A version of the firmware for a camera with a broken stabilizer. It never starts IBIS, so the camera starts faster and the IS icon does not blink.',
    steps: [
      'In the installer, select EPM2Mod and open Other options.',
      'Select Disable IBIS and install as usual.',
      'MENU → SETUP → Shooting Menu 2 → Image Stabilizer is then grayed out.',
    ],
    screens: [{ src: ui('image-stabilizer-gray.png'), alt: 'Shooting Menu 2 with Image Stabilizer grayed out' }],
  },
  {
    id: 'webcam',
    guide: 'guide/webcam',
    name: 'Webcam',
    summary: 'Use your camera with your own lenses as a webcam on your Mac over USB. Requires EPM2Mod firmware.',
    steps: [
      'Drag EPM2Mod to Applications, open it, and select Set up the webcam. Follow its three steps once.',
      'Switch the camera off, plug its USB cable into the Mac, and switch it on. On the USB screen, choose MTP and press OK.',
      'Choose EPM2Mod E-PM2 as the camera in your video app. The webcam starts by itself, with EPM2Mod closed.',
    ],
    screens: [{ src: ui('webcam-menu.png'), alt: 'The menu bar preview with the webcam live' }],
  },
  {
    id: 'tethered-shooting',
    guide: 'guide/tethered-shooting',
    name: 'Tethered shooting',
    summary: 'Send each photo over USB to a folder on your Mac as you shoot, ready for your editor.',
    steps: [
      'With the webcam firmware installed, connect the camera to your Mac and select MTP on the USB screen.',
      'Open EPM2Mod, select Tethered shooting and choose a folder.',
      'Select Start. Press the shutter button or select Take a photo.',
    ],
    screens: [{ src: ui('tethered-shooting.png'), alt: 'Tethered shooting with two photos received' }],
  },
  {
    id: 'playback-over-usb',
    guide: 'guide/playback-over-usb',
    name: 'Playback over USB',
    summary: 'Check your photos on the camera during tethered shooting without unplugging the cable.',
    steps: [
      'Start Tethered shooting.',
      'Press the playback button to see your newest photo. Press LEFT or RIGHT to browse.',
      'Press the shutter button halfway to go back to live view.',
    ],
    screens: [
      { src: ui('playback-raw-menu.png'), alt: 'The menu of a RAW photo in playback with the cursor on RAW Data Edit' },
    ],
  },
]
