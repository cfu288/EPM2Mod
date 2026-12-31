// The app's mode, as one reducer: the chooser at launch, then one tool at a time: the firmware installer, the film
// simulations, or the setup of the webcam and tethering (docs/dev/local-app.md). Each tool keeps its own reducer:
// flow.ts, looksFlow.ts, setupFlow.ts.

export type Tool = 'firmware' | 'looks' | 'webcam'
/** `gone`: the server stopped answering; every screen gives way to the one that says so. */
export type Mode = 'loading' | 'chooser' | 'gone' | Tool

/** The webcam and tethering are set up on this Mac: the chooser's card says so and offers to remove it. */
export type Suggest = '' | 'set-up'

export interface ModeState {
  mode: Mode
  /** This copy of the app can set up the webcam and tethering (the Mac app). */
  webcamHere: boolean
  suggest: Suggest
  /** Why the tool cannot change now: a firmware job writes (`busy`), or the user closed the app to move it
   * (`closed`: the menu is gone); '' when it can. */
  locked: '' | 'busy' | 'closed'
  /** Firmware mode was opened from the webcam's firmware screen: its last button leads back. */
  fromWebcam: boolean
  /** Pings in a row that the server did not answer. */
  misses: number
}

export type ModeAction =
  /** `writing`: the tool that shows the job the server is writing now (a page reloaded during a write). */
  | { type: 'probe'; webcamHere: boolean; suggest: Suggest; writing?: Tool }
  | { type: 'choose'; mode: Tool }
  | { type: 'open'; mode: Tool }
  | { type: 'home' }
  | { type: 'firmwareForWebcam' }
  | { type: 'lock'; why: ModeState['locked'] }
  | { type: 'suggest'; suggest: Suggest }
  | { type: 'setupDone' }
  | { type: 'ping'; ok: boolean }

export const initialMode: ModeState = {
  mode: 'loading',
  webcamHere: false,
  suggest: '',
  locked: '',
  fromWebcam: false,
  misses: 0,
}

/** What each tool is called in the chooser, the menu, the header and the browser tab. */
export const TOOL_TITLES: Record<Tool, string> = {
  firmware: 'Install or update firmware',
  looks: 'Film simulations',
  webcam: 'Set up webcam and tethering',
}

const isTool = (mode: Mode): mode is Tool => mode !== 'loading' && mode !== 'chooser' && mode !== 'gone'

/** The tools offered here, in the chooser's and the menu's order. */
export const tools = (s: ModeState): Tool[] => ['firmware', 'looks', ...(s.webcamHere ? (['webcam'] as const) : [])]

/** The header's menu shows: a tool is open and the user has not closed the app to move it. */
export const hasMenu = (s: ModeState) => isTool(s.mode) && s.locked !== 'closed'

/** The menu can take the user elsewhere: nothing is being written. */
export const canLeave = (s: ModeState) => hasMenu(s) && s.locked === ''

/** Home has a first screen to go back to. */
export const canGoHome = (s: ModeState) => canLeave(s) && s.webcamHere

/** The server is told the page is open while it answers and the user has not closed the app to move it. */
export const pinging = (s: ModeState) => s.mode !== 'gone' && s.locked !== 'closed'

export function reduceMode(state: ModeState, action: ModeAction): ModeState {
  switch (action.type) {
    case 'probe':
      if (state.mode !== 'loading') return state
      // with no webcam there is one job: the installer opens at once; a job the server is writing opens its tool
      return {
        ...state,
        webcamHere: action.webcamHere,
        suggest: action.webcamHere ? action.suggest : '',
        mode: action.writing ?? (action.webcamHere ? 'chooser' : 'firmware'),
      }
    case 'choose':
      if (state.mode !== 'chooser' || !tools(state).includes(action.mode)) return state
      return { ...state, mode: action.mode }
    case 'open':
      if (!canLeave(state) || state.mode === action.mode || !tools(state).includes(action.mode)) return state
      return { ...state, mode: action.mode, fromWebcam: false }
    case 'home':
      return canGoHome(state) ? { ...state, mode: 'chooser', fromWebcam: false } : state
    case 'firmwareForWebcam':
      if (state.mode !== 'webcam' || state.locked !== '') return state
      return { ...state, mode: 'firmware', fromWebcam: true }
    case 'lock':
      return state.locked === action.why ? state : { ...state, locked: action.why }
    case 'setupDone':
      // the webcam setup is done: back to the first screen, which now shows it set up
      return state.mode === 'webcam' ? { ...state, mode: 'chooser', suggest: 'set-up' } : state
    case 'suggest':
      // the webcam was removed or set up while the chooser shows
      return state.suggest === action.suggest ? state : { ...state, suggest: action.suggest }
    case 'ping':
      // two failed pings in a row: the server has ended
      if (!pinging(state)) return state
      if (action.ok) return state.misses === 0 ? state : { ...state, misses: 0 }
      return state.misses + 1 >= 2 ? { ...state, misses: 2, mode: 'gone' } : { ...state, misses: state.misses + 1 }
  }
}
