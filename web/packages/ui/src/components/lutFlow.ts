// The LUT screen's state and every move of it, as one reducer: LutCreator only renders the state and sends actions.
// Side effects (reading the files, the fit's worker, the save) stay in LutCreator.
import type { FitDone } from '../lib/lut'
import type { Cube } from '../lib/lut/cube'

/**
 * A LUT the reader chose. What a fit reports, and the end of a save, name the object they started with: once
 * another LUT has its place they change nothing, so a result never meets a file it was not fitted to.
 */
export interface LutFile {
  name: string
  cube: Cube
}

export interface State {
  file: LutFile | null
  /** A LUT refused for its input, which the reader may still fit: they know it is made for finished pictures. */
  refused: LutFile | null
  error: string | null
  /** Advice about the chosen LUT that does not stop the fit. */
  note: string | null
  /** The evaluations the running fit has done; null when no fit runs. */
  step: number | null
  fit: FitDone | null
  /** The photo of the preview. */
  photo: string
  /** The name on the camera. */
  name: string
  firmwareError: string | null
  firmwareRead: 'kept' | 'read' | null
}

export type Action =
  | { type: 'firmware'; read: 'kept' | 'read' | null; error: string | null }
  /** A LUT was read: `file` is null for one that is refused, and `name` is absent for one that cannot be read. */
  | {
      type: 'lut'
      file: LutFile | null
      error: string | null
      note: string | null
      name?: string
      refused?: LutFile
    }
  /** The reader says the refused LUT is made for finished pictures. */
  | { type: 'override' }
  | { type: 'start' }
  | { type: 'progress'; file: LutFile; step: number }
  | { type: 'fitted'; file: LutFile; fit: FitDone }
  | { type: 'failed'; file: LutFile; error: string }
  | { type: 'photo'; photo: string }
  | { type: 'name'; name: string }
  | { type: 'saved'; file: LutFile }

export const initial = (photo: string): State => ({
  file: null,
  refused: null,
  error: null,
  note: null,
  step: null,
  fit: null,
  photo,
  name: '',
  firmwareError: null,
  firmwareRead: null,
})

/** Whether a fit can start: a LUT is chosen, and it has no fit running and no result yet. */
export const canStart = (state: State) => state.file !== null && state.fit === null && state.step === null

/** Whether the running fit is the one of `file`. */
const fitting = (state: State, file: LutFile) => state.file === file && state.step !== null

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case 'firmware':
      return { ...state, firmwareRead: action.read, firmwareError: action.error }
    case 'lut':
      return {
        ...state,
        file: action.file,
        refused: action.refused ?? null,
        error: action.error,
        note: action.note,
        name: action.name ?? state.name,
        step: null,
        fit: null,
      }
    case 'override':
      return state.refused ? { ...state, file: state.refused, refused: null, error: null } : state
    case 'start':
      return canStart(state) ? { ...state, step: 0, error: null } : state
    case 'progress':
      return fitting(state, action.file) ? { ...state, step: action.step } : state
    case 'fitted':
      return fitting(state, action.file) ? { ...state, fit: action.fit, step: null } : state
    case 'failed':
      return fitting(state, action.file) ? { ...state, error: action.error, step: null } : state
    case 'photo':
      return { ...state, photo: action.photo }
    case 'name':
      return { ...state, name: action.name }
    case 'saved':
      // ready for the next LUT
      return state.file === action.file ? { ...state, file: null, fit: null, note: null, name: '' } : state
  }
}
