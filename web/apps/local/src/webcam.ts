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
  /** The address was copied to the clipboard just now. */
  copied: boolean
}

export type WebcamAction =
  | { type: 'server'; status: Status; error: string; fps: number; viewers?: number }
  | { type: 'width'; width: WebcamState['width'] }
  | { type: 'start' }
  | { type: 'stop' }
  | { type: 'copied'; on: boolean }
  | { type: 'failed'; error: string }

export const initialWebcam: WebcamState = {
  status: 'idle',
  error: '',
  width: 1280,
  fps: 0,
  viewers: 0,
  copied: false,
}

/** A session runs or is on its way: Start is replaced by Stop, and the size is fixed. */
export const running = (s: WebcamState) => ['starting', 'streaming', 'waiting'].includes(s.status)

/** The one line that says what is happening and what to do. */
export function sentence(s: WebcamState): string {
  switch (s.status) {
    case 'idle':
    case 'stopped':
      return 'Not started.'
    case 'starting':
      return 'Starting the camera. This takes up to 10 seconds.'
    case 'streaming':
      return s.viewers > 0
        ? 'Live. OBS is receiving the picture. Keep this page open during the call.'
        : 'Live, but nothing reads the picture yet: do step 3.'
    case 'waiting':
      return 'The camera is unplugged. Switch it off, plug it in again, switch it on, and choose MTP if it asks.'
    case 'stopping':
      return 'Stopping.'
    case 'error':
      return `Problem: ${plain(s.error)} Then select Start.`
    case 'unavailable':
      return 'The webcam works only in the developer version of EPM2Mod for now.'
  }
}

/** The server's sentence without the camera's raw values in brackets, with a capital and a full stop. */
export function plain(error: string): string {
  const text = error.replace(/\s*\([^()]*0x[0-9A-Fa-f]+[^()]*\)/g, '').trim()
  const first = text.charAt(0).toUpperCase() + text.slice(1)
  return /[.!?]$/.test(first) ? first : `${first}.`
}

/** A second line under the state, for the states that need one. */
export function detail(s: WebcamState): string {
  if (s.status === 'waiting')
    return 'The picture then comes back by itself, in OBS and in the call. If it does not come back within a minute, select Stop, then Start.'
  if (s.status === 'streaming' || s.status === 'starting')
    return 'Keep this page open while the webcam runs. OBS needs no new setup after a Stop and Start.'
  return ''
}

/** States the page marks as a problem to act on. */
export const alarming = (s: WebcamState) => s.status === 'waiting' || s.status === 'error'

export function reduceWebcam(state: WebcamState, action: WebcamAction): WebcamState {
  switch (action.type) {
    case 'server':
      // a Start the server has not seen yet stays "starting" until the server says otherwise
      if (state.status === 'starting' && ['idle', 'stopped'].includes(action.status)) return state
      return { ...state, status: action.status, error: action.error, fps: action.fps, viewers: action.viewers ?? 0 }
    case 'width':
      return running(state) ? state : { ...state, width: action.width }
    case 'start':
      return running(state) || state.status === 'unavailable' ? state : { ...state, status: 'starting', error: '' }
    case 'stop':
      return running(state) ? { ...state, status: 'stopping' } : state
    case 'copied':
      return { ...state, copied: action.on }
    case 'failed':
      return { ...state, status: 'error', error: action.error }
  }
}
