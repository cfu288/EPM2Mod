// The app's mode, as one reducer: the chooser at launch, then the firmware installer or the webcam setup, one at a time
// (experiments/2026-12-16-app-modes/DESIGN.md, experiments/2026-12-16-menubar/DESIGN.md). Each mode keeps its own
// reducer: flow.ts and setupFlow.ts.

export type Mode = 'loading' | 'chooser' | 'firmware' | 'webcam'

/** The webcam is set up on this Mac: the chooser's card says so and offers to remove it. */
export type Suggest = '' | 'set-up'

export interface ModeState {
  mode: Mode
  /** This copy of the app can set the camera up as a webcam (the Mac app). */
  webcamHere: boolean
  suggest: Suggest
  /** Why the mode cannot change now: a firmware job writes (`busy`), or the user closed the app to move it
   * (`closed`: the switch is gone); '' when it can. */
  locked: '' | 'busy' | 'closed'
  /** Firmware mode was opened from the webcam's firmware screen: its last button leads back. */
  fromWebcam: boolean
}

export type ModeAction =
  | { type: 'probe'; webcamHere: boolean; suggest: Suggest }
  | { type: 'choose'; mode: 'firmware' | 'webcam' }
  | { type: 'switch' }
  | { type: 'firmwareForWebcam' }
  | { type: 'lock'; why: ModeState['locked'] }
  | { type: 'suggest'; suggest: Suggest }
  | { type: 'home' }

export const initialMode: ModeState = {
  mode: 'loading',
  webcamHere: false,
  suggest: '',
  locked: '',
  fromWebcam: false,
}

/** The header's switch is offered: a mode is open, the webcam works here, and nothing is running. */
export const canSwitch = (s: ModeState) =>
  (s.mode === 'firmware' || s.mode === 'webcam') && s.webcamHere && s.locked === ''

/** The names the header and the browser tab show. */
export const MODE_NAMES = { firmware: 'Firmware', webcam: 'Webcam' } as const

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
      if (state.mode !== 'chooser' || (action.mode === 'webcam' && !state.webcamHere)) return state
      return { ...state, mode: action.mode }
    case 'switch':
      if (!canSwitch(state)) return state
      return { ...state, mode: state.mode === 'firmware' ? 'webcam' : 'firmware', fromWebcam: false }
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
