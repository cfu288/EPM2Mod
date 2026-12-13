// The tether page's state and every move in it, as one reducer: the page renders the state and sends actions; the
// server calls stay in the page.
import type { Keep, TetherState } from './api'

export interface State {
  /** Setup: choose the folder and the files. Running: the run's status from the server. */
  phase: 'setup' | 'running'
  folder: string
  keep: Keep
  /** The server's last answer about the run. */
  run: TetherState | null
  problem: string | null
  /** Setup after Start a new session: the folder field is focused with its text selected, so typing replaces it. */
  newSession: boolean
}

export type Action =
  | { type: 'loaded'; run: TetherState }
  | { type: 'folder'; folder: string }
  | { type: 'keep'; keep: Keep }
  | { type: 'started'; run: TetherState }
  | { type: 'polled'; run: TetherState }
  | { type: 'problem'; problem: string | null }
  | { type: 'again' }

export const initial: State = { phase: 'setup', folder: '', keep: 'both', run: null, problem: null, newSession: false }

const RUNNING = new Set<TetherState['status']>(['waiting', 'connected', 'reconnecting'])

/** The run holds or waits for the camera. */
export const running = (run: TetherState | null) => run !== null && RUNNING.has(run.status)

/** Start needs a full path. */
export const canStart = (state: State) => state.phase === 'setup' && /^(\/|~|[A-Za-z]:\\)/.test(state.folder.trim())

/** Take a photo needs a connected camera. */
export const canShoot = (state: State) => state.phase === 'running' && state.run?.status === 'connected'

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case 'loaded':
      // a run that is still going (the page was reloaded) comes back as running; otherwise its folder is the default
      return running(action.run)
        ? { ...state, phase: 'running', run: action.run, folder: action.run.folder, keep: action.run.only }
        : { ...state, folder: state.folder || action.run.folder, keep: action.run.only }
    case 'folder':
      return { ...state, folder: action.folder, problem: null }
    case 'keep':
      return { ...state, keep: action.keep }
    case 'started':
      return { ...state, phase: 'running', run: action.run, problem: null, newSession: false }
    case 'polled':
      return state.phase === 'running' ? { ...state, run: action.run } : state
    case 'problem':
      return { ...state, problem: action.problem }
    case 'again':
      // back to setup with the same folder and files, for the next set
      return { ...state, phase: 'setup', run: null, problem: null, newSession: true }
  }
}
