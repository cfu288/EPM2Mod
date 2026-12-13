// The Webcam screen's state, as one reducer: the page renders it and sends actions; the server calls stay in the
// component. The server's states are those of `camwebcam.Controller` (cli/src/epm2mod/camwebcam.py).

export type Status = 'idle' | 'starting' | 'streaming' | 'waiting' | 'stopping' | 'stopped' | 'error' | 'unavailable'

export interface WebcamState {
  status: Status
  error: string
  width: 1920 | 1280 | 640
  fps: number
  /** Programs reading the picture now, other than this page (OBS). */
  viewers: number
  /** OBS has read the picture in this visit to the page: its setup is done. */
  obsSeen: boolean
  /** What kind of problem the error is: `firmware` when the camera needs other firmware. */
  problem: string
  /** The stream's server for OBS, the same for every session: `http://127.0.0.1:8484`. */
  address: string
}

export type WebcamAction =
  | { type: 'server'; status: Status; error: string; fps: number; viewers?: number; address?: string; problem?: string }
  | { type: 'width'; width: WebcamState['width'] }
  | { type: 'start' }
  | { type: 'stop' }
  | { type: 'failed'; error: string }

export const initialWebcam: WebcamState = {
  status: 'idle',
  error: '',
  width: 1920,
  fps: 0,
  viewers: 0,
  address: 'http://127.0.0.1:8484',
  problem: '',
  obsSeen: false,
}

/** A session runs or is on its way: Start is replaced by Stop, and the size is fixed. */
export const running = (s: WebcamState) => ['starting', 'streaming', 'waiting'].includes(s.status)

/** The one line that says what is happening and what to do. */
export function sentence(s: WebcamState): string {
  switch (s.status) {
    case 'idle':
      return 'Not started. Do steps 1 and 2.'
    case 'stopped':
      return 'Stopped. OBS and the call show no picture until you select Start again.'
    case 'starting':
      return "Starting the camera. This takes up to 10 seconds, and up to a minute the first time, when EPM2Mod also downloads the program that turns the camera's video into a picture (about 30 MB)."
    case 'streaming':
      return s.viewers > 0
        ? 'Live. OBS is receiving the picture.'
        : 'Live, but OBS does not show the picture yet: do step 3.'
    case 'waiting':
      return 'The camera is unplugged. Switch it off, plug it in again, and switch it on: the picture then comes back by itself, in OBS and in the call.'
    case 'stopping':
      return 'Stopping.'
    case 'error':
      return `Problem: ${plain(s.error)} Then select Start.`
    case 'unavailable':
      return 'The webcam works on a Mac.'
  }
}

/** The server's sentence without the camera's raw values or the helper's notes in brackets, with a capital and a full stop. */
export function plain(error: string): string {
  const text = error.replace(/\s*\([^()]*(?:0x[0-9A-Fa-f]+|ImageCaptureCore)[^()]*\)/g, '').trim()
  const first = text.charAt(0).toUpperCase() + text.slice(1)
  return /[.!?]$/.test(first) ? first : `${first}.`
}

/** A second line under the state, for the states that need one. */
export function detail(s: WebcamState): string {
  if (s.status === 'waiting') return 'If it does not come back within a minute, select Stop, then Start.'
  if (s.status === 'streaming')
    return 'Keep this page open during the call. When you are done, select Stop, then Back to the installer.'
  return ''
}

/** States the page marks as a problem to act on. */
export const alarming = (s: WebcamState) => s.status === 'waiting' || s.status === 'error'

export function reduceWebcam(state: WebcamState, action: WebcamAction): WebcamState {
  switch (action.type) {
    case 'server':
      // a Start the server has not seen yet stays "starting" until the server says otherwise
      if (state.status === 'starting' && ['idle', 'stopped'].includes(action.status)) return state
      return {
        ...state,
        status: action.status,
        error: action.error,
        fps: action.fps,
        viewers: action.viewers ?? 0,
        address: action.address ?? state.address,
        problem: action.problem ?? '',
        obsSeen: state.obsSeen || (action.viewers ?? 0) > 0,
      }
    case 'width':
      return running(state) ? state : { ...state, width: action.width }
    case 'start':
      return running(state) || state.status === 'unavailable' ? state : { ...state, status: 'starting', error: '' }
    case 'stop':
      return running(state) ? { ...state, status: 'stopping' } : state
    case 'failed':
      return { ...state, status: 'error', error: action.error }
  }
}
