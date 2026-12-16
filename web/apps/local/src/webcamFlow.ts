// The Webcam screen's state, as one reducer: the page renders it and sends actions; the server calls stay in the
// component. The server's states are those of `camwebcam.Controller` (cli/src/epm2mod/camwebcam.py).

export type Status = 'idle' | 'starting' | 'streaming' | 'waiting' | 'stopping' | 'stopped' | 'error' | 'unavailable'

/** The switch of the camera "EPM2Mod E-PM2" for Zoom, Meet and FaceTime (`camdevice.Device`, cli/src/epm2mod). */
export type DeviceStatus = 'unavailable' | 'move' | 'off' | 'turning-on' | 'waiting' | 'on' | 'turning-off' | 'error'

export interface DeviceState {
  status: DeviceStatus
  error: string
  /** The macOS major version: where System Settings asks for the approval. */
  macos: number
  /** The page has sent a press that the server's answers do not show yet. */
  pending?: boolean
  /** The camera was turned off in this visit: the page says it is gone. */
  removed?: boolean
}

export interface WebcamState {
  status: Status
  error: string
  width: 1920 | 1280 | 640
  fps: number
  /** Programs reading the picture now, other than this page and the camera for calls (OBS). */
  viewers: number
  /** Calls reading the picture through the camera EPM2Mod E-PM2 (Zoom, Meet, FaceTime). */
  calls: number
  device: DeviceState
  /** The user closed this copy of the app to open the one in Applications (`move`) or a new download (`replace`). */
  closed: '' | 'move' | 'replace'
  /** The camera's heat warning is on; the session goes on. */
  warning: boolean
  /** The firmware date the webcam needs, and whether this installer writes it. */
  firmware: { need: string; installer: boolean }
  /** What kind of problem the error is: `firmware` when the camera needs other firmware. */
  problem: string
  /** The stream's server for OBS, the same for every session: `http://127.0.0.1:8484`. */
  address: string
  /** No new frame for over a second while streaming: the camera saves a photo or restarts its recording. */
  paused: boolean
  /** The user uses only OBS: the screen does not ask to add the camera to video apps. */
  obsOnly: boolean
  /** Why the last session stopped: `no app` when the last app closed the camera, '' for Stop. */
  ended: string
}

export type WebcamAction =
  | {
      type: 'server'
      status: Status
      error: string
      fps: number
      viewers?: number
      calls?: number
      address?: string
      problem?: string
      firmware?: WebcamState['firmware']
      warning?: boolean
      paused?: boolean
      width?: WebcamState['width']
      ended?: string
    }
  | { type: 'device'; status: DeviceStatus; error: string; macos: number }
  | { type: 'deviceTurn'; on: boolean }
  | { type: 'deviceFailed'; error: string }
  | { type: 'closed'; kind: 'move' | 'replace' }
  | { type: 'width'; width: WebcamState['width'] }
  | { type: 'start' }
  | { type: 'stop' }
  | { type: 'failed'; error: string }
  | { type: 'obsOnly'; on: boolean }

export const initialWebcam: WebcamState = {
  status: 'idle',
  error: '',
  width: 1920,
  fps: 0,
  viewers: 0,
  calls: 0,
  device: { status: 'unavailable', error: '', macos: 0 },
  closed: '',
  address: 'http://127.0.0.1:8484',
  problem: '',
  warning: false,
  firmware: { need: '', installer: false },
  paused: false,
  obsOnly: false,
  ended: '',
}

/** A session runs or is on its way: Start is replaced by Stop, and the size is fixed. */
export const running = (s: WebcamState) => ['starting', 'streaming', 'waiting'].includes(s.status)

/** The camera for calls can be used here: the Mac app on macOS 13 or later. */
export const hasDevice = (s: WebcamState) => s.device.status !== 'unavailable'

/** A request to macOS is going: the switch waits for it. */
export const deviceBusy = (s: WebcamState) => ['turning-on', 'turning-off'].includes(s.device.status)

/** The switch shows On: on, or on its way there. */
export const deviceChecked = (s: WebcamState) => ['on', 'turning-on', 'waiting'].includes(s.device.status)

/** macOS refused this copy of the app (code signature or validation): only a new copy helps, so the box is hidden. */
export const needsNewCopy = (s: WebcamState) =>
  s.device.status === 'error' && /OSSystemExtensionError (8|9)\b/.test(s.device.error)

/** A refusal from macOS in plain words, with what to do. The codes are those of `OSSystemExtensionError`. */
export function deviceProblem(error: string): string {
  const code = /OSSystemExtensionError (\d+)/.exec(error)?.[1]
  switch (code) {
    case undefined:
      return `${plain(error.replace(/^failed:\s*/i, ''))} Select Try again.`
    case '3':
    case '4':
      return 'Your Mac did not find the camera in this copy of EPM2Mod. Open EPM2Mod from the Applications folder, then select Try again.'
    case '8':
    case '9':
      return 'Your Mac did not accept this copy of EPM2Mod. Get a new copy:'
    case '10':
      return "Your Mac's settings do not allow added cameras. On a Mac from your work or school, its administrator decides this."
    case '11':
    case '12':
      return 'The request was cancelled. Select Try again.'
    case '13':
      return 'Your Mac needs your password. Select Try again, and give it when asked.'
    default:
      return `The camera could not be added (macOS error ${code}). Restart your Mac, then select Try again.`
  }
}

/** The screens, one per state (experiments/2026-12-15-webcam-controls/DESIGN.md, section 2). */
export type Screen =
  | 'unavailable'
  | 'closed'
  | 'firmware'
  | 'move'
  | 'new-copy'
  | 'approve'
  | 'ext-problem'
  | 'turn-on'
  | 'ready'
  | 'connecting'
  | 'unplugged'
  | 'photo'
  | 'warm'
  | 'live'
  | 'stopping'
  | 'stopped'
  | 'problem'

/** The setup screens: no preview and no Settings. */
export const SETUP: Screen[] = ['firmware', 'move', 'new-copy', 'approve', 'ext-problem', 'turn-on']

/** The screen for the state: the first that applies wins. */
export function screen(s: WebcamState): Screen {
  if (s.status === 'unavailable') return 'unavailable'
  if (s.closed) return 'closed'
  if (s.status === 'error' && s.problem === 'firmware') return 'firmware'
  if (!running(s)) {
    if (s.device.status === 'move') return 'move'
    if (needsNewCopy(s)) return 'new-copy'
    if (['turning-on', 'waiting'].includes(s.device.status)) return 'approve'
    if (s.device.status === 'error') return 'ext-problem'
    if (s.device.status === 'off' && !s.device.removed && !s.obsOnly) return 'turn-on'
  }
  switch (s.status) {
    case 'starting':
      return 'connecting'
    case 'waiting':
      return 'unplugged'
    case 'streaming':
      return s.paused ? 'photo' : s.warning ? 'warm' : 'live'
    case 'stopping':
      return 'stopping'
    case 'stopped':
      return 'stopped'
    case 'error':
      return 'problem'
    default:
      return 'ready'
  }
}

/** Video apps see EPM2Mod E-PM2: the auto-start works. */
const callsReady = (s: WebcamState) => s.device.status === 'on'

/** The one line that says what is happening and what to do. */
export function line(s: WebcamState): string {
  switch (screen(s)) {
    case 'unavailable':
      return 'The webcam works on a Mac.'
    case 'closed':
      return s.closed === 'move'
        ? 'EPM2Mod is closed. Next: finish moving it.'
        : 'EPM2Mod is closed. Next: get a new copy.'
    case 'firmware':
      return s.firmware.need
        ? `This camera needs the webcam firmware: EPM2Mod ${s.firmware.need} or later.`
        : 'This camera needs the webcam firmware.'
    case 'move':
      return 'To use the camera in video apps, move EPM2Mod to your Applications folder.'
    case 'new-copy':
      return 'Your Mac did not accept this copy of EPM2Mod. Get a new copy.'
    case 'approve':
      return 'Allow the camera EPM2Mod E-PM2 on your Mac.'
    case 'ext-problem':
      return deviceProblem(s.device.error)
    case 'turn-on':
      return 'Add the camera EPM2Mod E-PM2 to your video apps. You do this once.'
    case 'ready':
      return callsReady(s)
        ? `${PLUG} Then choose EPM2Mod E-PM2 in your video app.`
        : `${PLUG} Then select Start. The stream address is under Settings.`
    case 'connecting':
      return 'Connecting to the camera.'
    case 'unplugged':
      return 'The camera stopped answering. Check its cable and battery: the picture comes back by itself.'
    case 'photo':
      return 'The picture paused: the camera is saving a photo. It comes back by itself.'
    case 'warm':
      return 'Live. The camera is warm: move it somewhere cooler. EPM2Mod stops before it overheats.'
    case 'live':
      if (s.calls > 0 && s.viewers > 0) return 'Live in your call and your streaming app.'
      if (s.calls > 0) return 'Live in your call.'
      if (s.viewers > 0) return 'Live in your streaming app.'
      return callsReady(s)
        ? 'Live. Choose EPM2Mod E-PM2 as the camera in your video app.'
        : 'Live. For a streaming app, copy the address under Settings.'
    case 'stopping':
      return 'Stopping.'
    case 'stopped':
      return (
        (s.ended === 'no app' ? 'Stopped: no app is using the camera. ' : 'Stopped. ') +
        (callsReady(s)
          ? "The camera's screen and settings are as before, and you can unplug it. A video app that chooses EPM2Mod E-PM2 starts it again."
          : "The camera's screen and settings are as before, and you can unplug it.")
      )
    case 'problem':
      return problemParts(s.error)[0]
  }
}

/** The physical order that brings up the camera's USB screen (it shows only when plugged in while off). */
const PLUG =
  'Switch the camera off, plug it into this Mac and switch it on. On its USB screen, choose MTP and press OK.'

/** A server sentence "cause: what to do" as a short line and the steps under it; no colon: the line alone. */
export function problemParts(error: string): [string, string] {
  const text = plain(error)
  const at = text.indexOf(': ')
  if (at < 0) return [text, '']
  const rest = text.slice(at + 2)
  return [`${text.slice(0, at)}.`, rest.charAt(0).toUpperCase() + rest.slice(1)]
}

/** Screens the page marks as a problem to act on. */
export const alarming = (s: WebcamState) =>
  ['firmware', 'new-copy', 'ext-problem', 'unplugged', 'warm', 'problem'].includes(screen(s))

/** The server's sentence without the camera's raw values or the helper's notes in brackets, with a capital and a full stop. */
export function plain(error: string): string {
  const text = error.replace(/\s*\([^()]*(?:0x[0-9A-Fa-f]+|ImageCaptureCore)[^()]*\)/g, '').trim()
  const first = text.charAt(0).toUpperCase() + text.slice(1)
  return /[.!?]$/.test(first) ? first : `${first}.`
}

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
        calls: action.calls ?? 0,
        address: action.address ?? state.address,
        problem: action.problem ?? '',
        firmware: action.firmware ?? state.firmware,
        warning: action.warning ?? false,
        paused: action.paused ?? false,
        ended: action.ended ?? '',
        // a running session's size is the server's: a video app may have started it
        width: running({ ...state, status: action.status }) && action.width ? action.width : state.width,
      }
    case 'width':
      return running(state) ? state : { ...state, width: action.width }
    case 'start':
      return running(state) || state.status === 'unavailable' ? state : { ...state, status: 'starting', error: '' }
    case 'stop':
      return running(state) ? { ...state, status: 'stopping' } : state
    case 'failed':
      return { ...state, status: 'error', error: action.error }
    case 'device':
      // a press the server has not seen yet stays as pressed until the server answers with the request going
      if (state.device.pending && ['off', 'on'].includes(action.status) && action.status !== target(state))
        return { ...state, device: { ...state.device, macos: action.macos } }
      return {
        ...state,
        device: {
          status: action.status,
          error: action.error,
          macos: action.macos,
          removed: action.status === 'off' && (state.device.status === 'turning-off' || state.device.removed === true),
        },
      }
    case 'deviceTurn':
      if (!['off', 'on', 'error', 'waiting'].includes(state.device.status)) return state
      return {
        ...state,
        device: { ...state.device, status: action.on ? 'turning-on' : 'turning-off', error: '', pending: true },
      }
    case 'closed':
      return { ...state, closed: action.kind }
    case 'obsOnly':
      return { ...state, obsOnly: action.on }
    case 'deviceFailed':
      return { ...state, device: { ...state.device, status: 'error', error: action.error, pending: false } }
  }
}

/** Where a going request leads. */
const target = (s: WebcamState) => (s.device.status === 'turning-on' ? 'on' : 'off')
