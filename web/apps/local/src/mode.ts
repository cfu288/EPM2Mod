// The app's mode, as one reducer: the chooser at launch, then one tool at a time: the firmware installer, the webcam
// setup or tethered shooting (experiments/2026-12-16-app-modes/DESIGN.md, experiments/2026-12-16-menubar/DESIGN.md,
// experiments/2026-12-17-app-menu/DESIGN.md). Each tool keeps its own reducer: flow.ts, setupFlow.ts, tetherFlow.ts.

export type Tool = 'firmware' | 'webcam' | 'tether'
export type Mode = 'loading' | 'chooser' | Tool

/** The webcam is set up on this Mac: the chooser's card says so and offers to remove it. */
export type Suggest = '' | 'set-up'

export interface ModeState {
  mode: Mode
  /** This copy of the app can set the camera up as a webcam (the Mac app). */
  webcamHere: boolean
  /** The connected camera runs a build with tethered shooting, or a tether run is going (`GET /api/tether`). */
  tetherHere: boolean
  suggest: Suggest
  /** Why the tool cannot change now: a firmware job writes (`busy`), or the user closed the app to move it
   * (`closed`: the menu is gone); '' when it can. */
  locked: '' | 'busy' | 'closed'
  /** Firmware mode was opened from the webcam's firmware screen: its last button leads back. */
  fromWebcam: boolean
}

export type ModeAction =
  | { type: 'probe'; webcamHere: boolean; suggest: Suggest }
  | { type: 'choose'; mode: Tool }
  | { type: 'open'; mode: Tool }
  | { type: 'startOver' }
  | { type: 'tether'; here: boolean }
  | { type: 'firmwareForWebcam' }
  | { type: 'lock'; why: ModeState['locked'] }
  | { type: 'suggest'; suggest: Suggest }
  | { type: 'home' }

export const initialMode: ModeState = {
  mode: 'loading',
  webcamHere: false,
  tetherHere: false,
  suggest: '',
  locked: '',
  fromWebcam: false,
}

/** The names the header, the browser tab and the menu show. */
export const MODE_NAMES = { firmware: 'Firmware', webcam: 'Webcam', tether: 'Tethered shooting' } as const

/** What each tool is called in the chooser and in the menu. */
export const TOOL_TITLES: Record<Tool, string> = {
  firmware: 'Install or update firmware',
  webcam: 'Set up the webcam',
  tether: 'Tethered shooting',
}

const isTool = (mode: Mode): mode is Tool => mode === 'firmware' || mode === 'webcam' || mode === 'tether'

/** The tools offered here, in the chooser's and the menu's order. Tethered shooting stays while it is open, so a
 * pulled cable does not close it. */
export const tools = (s: ModeState): Tool[] => [
  'firmware',
  ...(s.webcamHere ? (['webcam'] as const) : []),
  ...(s.tetherHere || s.mode === 'tether' ? (['tether'] as const) : []),
]

/** The header's menu shows: a tool is open and the user has not closed the app to move it. */
export const hasMenu = (s: ModeState) => isTool(s.mode) && s.locked !== 'closed'

/** The menu can take the user elsewhere: nothing is being written. */
export const canLeave = (s: ModeState) => hasMenu(s) && s.locked === ''

/** Start over has a first screen to go back to. */
export const canStartOver = (s: ModeState) => canLeave(s) && s.webcamHere

export function reduceMode(state: ModeState, action: ModeAction): ModeState {
  switch (action.type) {
    case 'probe':
      if (state.mode !== 'loading') return state
      // with no webcam there is one job: the installer opens at once
      return {
        ...state,
        webcamHere: action.webcamHere,
        suggest: action.webcamHere ? action.suggest : '',
        mode: action.webcamHere ? 'chooser' : 'firmware',
      }
    case 'choose':
      if (state.mode !== 'chooser' || !tools(state).includes(action.mode)) return state
      return { ...state, mode: action.mode }
    case 'open':
      if (!canLeave(state) || state.mode === action.mode || !tools(state).includes(action.mode)) return state
      return { ...state, mode: action.mode, fromWebcam: false }
    case 'startOver':
      return canStartOver(state) ? { ...state, mode: 'chooser', fromWebcam: false } : state
    case 'tether':
      return state.tetherHere === action.here ? state : { ...state, tetherHere: action.here }
    case 'firmwareForWebcam':
      if (state.mode !== 'webcam' || state.locked !== '') return state
      return { ...state, mode: 'firmware', fromWebcam: true }
    case 'lock':
      return state.locked === action.why ? state : { ...state, locked: action.why }
    case 'home':
      // the webcam setup is done: back to the first screen, which now shows it set up
      return state.mode === 'webcam' ? { ...state, mode: 'chooser', suggest: 'set-up' } : state
    case 'suggest':
      // the webcam was removed or set up while the chooser shows
      return state.suggest === action.suggest ? state : { ...state, suggest: action.suggest }
  }
}
