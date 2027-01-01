// The steps of a flash on the camera: the one source of their text and drawings for the installer, the site and the
// Markdown guide (docs/images/flashing/*.svg and the table in docs/user/flashing.md, kept equal by flashSvgs.test.tsx).
// The order is the one of docs/user/flashing.md and the camera log: the camera takes an update when OK and ON/OFF are
// held together, OK first; the lamp stays lit while it writes and blinks when it is done.

/** What the drawing of a step shows. */
export interface FlashScene {
  /** The view from below: the battery and card go in under the cover. */
  card?: boolean
  /** ON/OFF: pressed once, or twice (off, then on). */
  power?: 'press' | 'twice'
  /** The hold, in order: OK, then ON/OFF too, until the lamp stays lit, then let go of both. */
  hold?: boolean
  /** The orange lamp on the front: lit, or blinking. */
  lamp?: 'lit' | 'blink'
  /** Nothing is pressed: the user waits. */
  handsOff?: boolean
  /** MENU, to find after the update. */
  menu?: boolean
}

export interface FlashStep {
  /** A stable name, for file names and tests. */
  id: string
  /** What the user does. */
  text: string
  /** What the drawing shows, one sentence. */
  alt: string
  scene: FlashScene
}

export const FLASH_STEPS: readonly FlashStep[] = [
  {
    id: 'card',
    text: 'Open the cover on the bottom of the camera, insert a charged battery and the SD card, and close the cover.',
    alt: 'The battery and card cover on the bottom of the camera.',
    scene: { card: true },
  },
  {
    id: 'off',
    text: 'If the screen is on, press ON/OFF to turn the camera off.',
    alt: 'ON/OFF on the top of the camera is pressed.',
    scene: { power: 'press' },
  },
  {
    id: 'hold',
    text: 'Press and hold OK (the center of the arrow pad). While holding OK, press and hold ON/OFF too. Keep holding both until the orange light on the front stays lit, then let go of both.',
    alt: 'OK is held, then ON/OFF too, the lamp on the front lights, and both are let go.',
    scene: { hold: true },
  },
  {
    id: 'wait',
    text: 'Wait 1 to 2 minutes until the light blinks. Do not touch or turn off the camera while the light is lit.',
    alt: 'The lamp on the front stays lit while the camera writes the update.',
    scene: { lamp: 'lit', handsOff: true },
  },
  {
    id: 'done',
    text: 'When the light blinks, the update is complete. Press ON/OFF to turn the camera off, then press it again to turn it back on. Continue below the slides.',
    alt: 'The lamp on the front blinks and ON/OFF is pressed twice.',
    scene: { lamp: 'blink', power: 'twice' },
  },
]

/** The source of the camera drawings, for the page's footer and the guide. */
export const FLASH_CREDIT = 'Camera drawings: Olympus PEN E-PM2 instruction manual, pages 8 and 9.'

/** Where MENU is, for the check after the update (not a flash step). */
export const FIND_MENU: FlashStep = {
  id: 'menu',
  text: 'Find the MENU button at the lower left of the arrow pad.',
  alt: 'The MENU button at the lower left of the arrow pad, on the back of the camera.',
  scene: { menu: true },
}

/** The menu path that loads the look pack, in the camera's menu names (LOAD_LOOKS_PATH in cli/src/epm2mod/camera_steps.py). */
export const LOAD_LOOKS_PATH = 'MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK'

/** Where the camera shows the version of its firmware (the check-firmware step in cli/src/epm2mod/camera_steps.py). */
export const FIRMWARE_PATH = 'MENU → SETUP → wrench tab → Firmware'

/** The file of a step's drawing in docs/images/flashing/. */
export const flashSvgName = (index: number) =>
  `${String(index + 1).padStart(2, '0')}-${FLASH_STEPS[index]?.id ?? ''}.svg`

export type FlashAction = { type: 'next' } | { type: 'prev' } | { type: 'go'; index: number }

/** The step on show: the steps are in order, so the ends do not wrap. */
export function flashStep(index: number, action: FlashAction): number {
  const last = FLASH_STEPS.length - 1
  const to = { next: index + 1, prev: index - 1, go: action.type === 'go' ? action.index : index }[action.type]
  return Math.min(last, Math.max(0, to))
}
