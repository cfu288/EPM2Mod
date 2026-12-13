// The steps of a flash on the camera: the one source of their text and drawings for the installer, the site and the
// Markdown guide (docs/images/flashing/*.svg and the table in docs/user/flashing.md, kept equal by flashSvgs.test.tsx).
// The order is the one of docs/user/flashing.md and the camera log: the camera takes an update when it starts with OK
// held, the lamp stays lit while it writes and blinks when it is done.

/** What the drawing of a step shows. */
export interface FlashScene {
  /** The SD card goes into the bottom of the camera. */
  card?: boolean
  /** OK: held down, or held until the lamp lights and then let go. */
  ok?: 'hold' | 'release'
  /** ON/OFF: pointed at, held down with OK, let go with OK, or pressed twice. */
  power?: 'point' | 'hold' | 'release' | 'twice'
  /** MENU, to find after the update. */
  menu?: boolean
  /** Nothing is pressed: the user waits. */
  handsOff?: boolean
  /** The orange lamp on the front: lit, lit once OK is let go (with ok 'release'), or blinking. */
  lamp?: 'lit' | 'lights' | 'blink'
}

export interface FlashStep {
  /** A stable name, for file names and tests. */
  id: string
  /** What the user does, one sentence. */
  text: string
  /** What the drawing shows, one sentence. */
  alt: string
  scene: FlashScene
}

export const FLASH_STEPS: readonly FlashStep[] = [
  {
    id: 'card',
    text: 'Open the cover on the bottom of the camera and put in a charged battery and the SD card.',
    alt: 'The SD card goes into the bottom of the camera.',
    scene: { card: true },
  },
  {
    id: 'off',
    text: 'Make sure the camera is off: if the screen is on, press ON/OFF on the top.',
    alt: 'The ON/OFF button on top of the camera.',
    scene: { power: 'point' },
  },
  {
    id: 'hold-ok',
    text: 'Read slides 4 and 5 first. Then, with the camera off, press OK, the center of the arrow pad, and keep holding it.',
    alt: 'The OK button in the center of the arrow pad is held down.',
    scene: { ok: 'hold' },
  },
  {
    id: 'power-on',
    text: 'Keep holding OK, then press and hold ON/OFF as well. Keep both held until the orange lamp on the front stays lit.',
    alt: 'OK and ON/OFF are both held down.',
    scene: { ok: 'hold', power: 'hold' },
  },
  {
    id: 'let-go',
    text: 'When the orange lamp on the front of the camera stays lit, let go of both buttons.',
    alt: 'The lamp on the front lights and both buttons are let go.',
    scene: { ok: 'release', power: 'release', lamp: 'lights' },
  },
  {
    id: 'wait',
    text: 'Do not touch or turn off the camera: the lamp blinks after 1 to 2 minutes.',
    alt: 'The lamp on the front stays lit while the camera writes the update.',
    scene: { lamp: 'lit', handsOff: true },
  },
  {
    id: 'done',
    text: 'When the lamp blinks, the update is done: press ON/OFF to turn the camera off and on again, then go on below the slides.',
    alt: 'The lamp on the front blinks and ON/OFF is pressed twice.',
    scene: { lamp: 'blink', power: 'twice' },
  },
]

/** Where MENU is, for the check after the update (not a flash step). */
export const FIND_MENU: FlashStep = {
  id: 'menu',
  text: 'Find MENU at the lower left of the arrow pad.',
  alt: 'The MENU button at the lower left of the arrow pad, on the back of the camera.',
  scene: { menu: true },
}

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
