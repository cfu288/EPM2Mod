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
  /** Camera screens under public/ui/. */
  screens: { src: string; alt: string }[]
}

export const features: Feature[] = [
  {
    id: 'film-simulations',
    guide: 'guide/film-looks',
    name: 'Film simulations',
    summary: 'Film simulations such as Portra and Ektachrome replace the Olympus art filters.',
    steps: [
      'Install EPM2Mod with the installer. It writes the firmware and the film simulations to the SD card.',
      'MENU → SETUP → Custom Menu → J → Load Looks → Load.',
      'Press OK, select Picture Mode, and scroll right past Custom.',
    ],
    screens: [{ src: 'ui/quick-menu-portra.png', alt: 'The quick menu with Picture Mode on Portra 400' }],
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
      { src: 'ui/shooting-menu-2.png', alt: 'Shooting Menu 2 with Time Lapse Settings' },
      { src: 'ui/time-lapse-settings.png', alt: 'The Time Lapse Settings screen' },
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
      'To calibrate, put the camera flat, then MENU → SETUP → Custom Menu → J → Level Adjust → Adjust.',
    ],
    screens: [
      { src: 'ui/level-gauge.png', alt: 'The level gauge in live view' },
      { src: 'ui/level-adjust.png', alt: 'Level Adjust with Adjust selected' },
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
        src: 'ui/peaking-live-view.png',
        alt: 'Live view in MF on the camera, with red peaking lines around each patch of a color chart',
      },
      { src: 'ui/peaking-list.png', alt: 'Custom Menu A with the Peaking list' },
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
      { src: 'ui/lowest-ss-row.png', alt: 'Custom Menu E with the Lowest S/S Setting row' },
      { src: 'ui/lowest-ss-list.png', alt: 'Lowest S/S Setting set to 1/15' },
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
      { src: 'ui/spot-metering-row.png', alt: 'Custom Menu E with the Spot Metering row' },
      { src: 'ui/spot-metering-page.png', alt: 'The Spot Metering page with Spot, Spot Hilight and Spot Shadow' },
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
        src: 'ui/light-box-camera.png',
        alt: 'Light Box on the camera: two photos of a color chart side by side, the right one framed in green',
      },
      { src: 'ui/light-box-info.png', alt: 'The ▶ Info list with Light Box set to On' },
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
      { src: 'ui/art-bkt-rows.png', alt: 'The ART BKT screen with Portra 400 and Velvia set to On' },
      { src: 'ui/art-bkt-raw-edit.png', alt: 'RAW Data Edit with Current, Custom1, Custom2, ART BKT and No' },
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
      { src: 'ui/preset-mf-fn-function.png', alt: 'The Fn Function picker at Preset MF with its help text' },
      { src: 'ui/preset-mf-live-view.png', alt: 'Live view in MF with PreMF 2m 1.7-2.5m at the top left' },
    ],
  },
  {
    id: 'mysets',
    guide: 'guide/mysets',
    name: 'Mysets on Fn and the top menu',
    summary: 'Switch to a saved Myset with one press of Fn, or choose it on the top menu in place of iAUTO.',
    steps: [
      'Set the camera the way you want it. Then MENU → SETUP → Shooting Menu 1 → Reset/Myset → Myset1 → Set.',
      'MENU → SETUP → Custom Menu → B. Button/Dial → Button Function → Fn Function → Myset1.',
      'Press Fn to switch to Myset1. Press Fn again to go back.',
      'For the top menu: MENU → SETUP → Custom Menu → B. Button/Dial → Mysets for iAUTO → On.',
    ],
    screens: [
      { src: 'ui/myset-top-menu-camera.png', alt: "The camera's top menu with My1 to My4 where iAUTO was" },
      { src: 'ui/myset-fn-function.png', alt: 'The Fn Function picker at Myset1 with its help text' },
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
    screens: [{ src: 'ui/image-stabilizer-gray.png', alt: 'Shooting Menu 2 with Image Stabilizer grayed out' }],
  },
  {
    id: 'webcam',
    guide: 'guide/webcam',
    name: 'Webcam',
    summary:
      'The camera works as a webcam on a Mac over its USB cable, so your video calls and recordings use your own lenses. It needs the EPM2Mod firmware that the installer writes.',
    steps: [
      'Install EPM2Mod with the installer. Drag EPM2Mod to Applications, open it, and select Use the camera as a webcam.',
      'The first time, select Add to video apps and allow EPM2Mod in System Settings as the page shows.',
      'Switch the camera off, plug its USB cable into the Mac, and switch it on. On the USB screen, choose MTP and press OK.',
      'Select Start, then choose EPM2Mod E-PM2 as the camera in your video app.',
    ],
    screens: [],
  },
]
