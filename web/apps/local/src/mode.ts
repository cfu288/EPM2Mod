// The app's mode, as one reducer: the chooser at launch, then the firmware installer or the webcam, one at a time
// (experiments/2026-12-16-app-modes/DESIGN.md). Each mode keeps its own reducer: flow.ts and webcamFlow.ts.

export type Mode = 'loading' | 'chooser' | 'firmware' | 'webcam'

/** Why the chooser marks the webcam: the camera is added to video apps, or a session runs now. */
export type Suggest = '' | 'set-up' | 'live'

export interface ModeState {
  mode: Mode
  /** This copy of the app can drive the camera as a webcam (the Mac app). */
  webcamHere: boolean
  suggest: Suggest
  /** A session runs or a firmware job writes: the mode cannot change. */
  locked: boolean
  /** Firmware mode was opened from the webcam's firmware screen: its last button leads back. */
  fromWebcam: boolean
}

export type ModeAction =
  | { type: 'probe'; webcamHere: boolean; suggest: Suggest }
  | { type: 'choose'; mode: 'firmware' | 'webcam' }
  | { type: 'switch' }
  | { type: 'firmwareForWebcam' }
  | { type: 'lock'; on: boolean }

export const initialMode: ModeState = {
  mode: 'loading',
  webcamHere: false,
  suggest: '',
  locked: false,
  fromWebcam: false,
}

/** The header's switch is offered: a mode is open, the webcam works here, and nothing is running. */
export const canSwitch = (s: ModeState) => (s.mode === 'firmware' || s.mode === 'webcam') && s.webcamHere && !s.locked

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
      if (state.mode !== 'webcam' || state.locked) return state
      return { ...state, mode: 'firmware', fromWebcam: true }
    case 'lock':
      return state.locked === action.on ? state : { ...state, locked: action.on }
  }
}
