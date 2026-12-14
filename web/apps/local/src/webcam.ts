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
  /** OBS has read the picture in this visit to the page: its setup is done. */
  obsSeen: boolean
  /** The firmware date the webcam needs, and whether this installer writes it. */
  firmware: { need: string; installer: boolean }
  /** What kind of problem the error is: `firmware` when the camera needs other firmware. */
  problem: string
  /** The stream's server for OBS, the same for every session: `http://127.0.0.1:8484`. */
  address: string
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
    }
  | { type: 'device'; status: DeviceStatus; error: string; macos: number }
  | { type: 'deviceTurn'; on: boolean }
  | { type: 'deviceFailed'; error: string }
  | { type: 'closed'; kind: 'move' | 'replace' }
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
  calls: 0,
  device: { status: 'unavailable', error: '', macos: 0 },
  closed: '',
  address: 'http://127.0.0.1:8484',
  problem: '',
  obsSeen: false,
  warning: false,
  firmware: { need: '', installer: false },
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

/** The lead of step 1, by the switch's state. */
export function stepOneLead(s: WebcamState): string {
  if (s.device.status === 'move') return 'First move EPM2Mod to your Applications folder:'
  if (s.device.removed) return 'To use the camera in Zoom, Meet or FaceTime again, check this box:'
  if (needsNewCopy(s)) return 'Zoom, Meet and FaceTime:'
  if (s.device.status === 'error') return 'Step 1 did not work:'
  if (s.device.status === 'off') return 'For Zoom, Meet or FaceTime only: check this box (the first time).'
  return 'Zoom, Meet and FaceTime:'
}

/** The line under the switch. */
export function deviceSentence(s: WebcamState): string {
  switch (s.device.status) {
    case 'unavailable':
      return ''
    case 'move':
      return 'Zoom, Meet and FaceTime can use the camera only when EPM2Mod is in your Applications folder.'
    case 'off':
      return s.device.removed
        ? ''
        : 'Your call apps then list a camera named EPM2Mod E-PM2. Your Mac asks you to allow it once.'
    case 'turning-on':
      return 'Turning on.'
    case 'waiting':
      return 'Allow the camera on your Mac:'
    case 'on':
      return running(s) ? 'On.' : 'On. If a call app is open, make it see the camera:'
    case 'turning-off':
      return 'Turning off.'
    case 'error':
      return `Problem: ${deviceProblem(s.device.error)}`
  }
}

/** A refusal from macOS in plain words, with what to do. The codes are those of `OSSystemExtensionError`. */
export function deviceProblem(error: string): string {
  const code = /OSSystemExtensionError (\d+)/.exec(error)?.[1]
  switch (code) {
    case undefined:
      return `${plain(error.replace(/^failed:\s*/i, ''))} Check the box again.`
    case '3':
    case '4':
      return 'Your Mac did not find the camera in this copy of EPM2Mod. Open EPM2Mod from the Applications folder, then check the box again.'
    case '8':
    case '9':
      return 'Your Mac did not accept this copy of EPM2Mod. Get a new copy:'
    case '10':
      return "Your Mac's settings do not allow added cameras. On a Mac from your work or school, its administrator decides this."
    case '11':
    case '12':
      return 'The request was cancelled. Check the box again.'
    case '13':
      return 'Your Mac needs your password. Check the box again, and give it when asked.'
    default:
      return `The camera could not be added (macOS error ${code}). Restart your Mac, then check the box again.`
  }
}

/** The one line that says what is happening and what to do. */
export function sentence(s: WebcamState): string {
  if (!running(s) && s.device.status === 'waiting') return 'Next: finish step 1 to add EPM2Mod E-PM2 to your call apps.'
  if (!running(s) && s.device.status === 'error') return 'Step 1 did not work. Do the steps under it.'
  switch (s.status) {
    case 'idle':
      if (s.device.removed)
        return 'EPM2Mod E-PM2 is removed. If Zoom is open, select Zoom > Quit Zoom (FaceTime: FaceTime > Quit FaceTime; Meet: reload its tab) so the camera leaves its list.'
      if (!hasDevice(s)) return 'Not started. Do steps 1 and 2.'
      if (s.device.status === 'move') return 'Not started. Do step 1 first.'
      return s.device.status === 'on'
        ? 'Zoom, Meet and FaceTime are ready. Next: do step 2.'
        : 'Not started. Start with step 1.'
    case 'stopped':
      return "Stopped. The camera's screen and settings are back as before, and you can unplug it now. OBS and the call show no picture until you select Start again."
    case 'starting':
      return "Starting the camera. This takes up to 10 seconds, and up to a minute the first time, when EPM2Mod also downloads the program that turns the camera's video into a picture (about 30 MB)."
    case 'streaming':
      if (s.calls > 0 && s.viewers > 0) return 'Live. Your call and OBS are receiving the picture.'
      if (s.calls > 0) return 'Live. Your call is receiving the picture. When you are done, select Stop.'
      if (s.viewers > 0) return 'Live. OBS is receiving the picture.'
      return hasDevice(s)
        ? s.device.status === 'on'
          ? 'Live. In your call, choose EPM2Mod E-PM2 as the camera:'
          : 'Live. Check the box in step 1 to use the picture in a call.'
        : 'Live, but OBS does not show the picture yet: do step 3.'
    case 'waiting':
      return 'The camera stopped answering: its cable came out, or its battery is empty. Put in a charged battery if it is empty. Then switch the camera off, plug the cable straight into this Mac, switch the camera on, and choose MTP on its USB screen: the picture then comes back by itself, in OBS and in the call.'
    case 'stopping':
      return 'Stopping.'
    case 'error':
      return s.problem === 'firmware' ? `Problem: ${plain(s.error)}` : `Problem: ${plain(s.error)} Then select Start.`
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
  if (s.status === 'streaming' && s.warning)
    return "The camera's heat warning is on. The webcam keeps running. If the camera gets hotter, EPM2Mod stops the webcam before the camera switches itself off. A cooler room or a shaded place helps."
  if (s.status === 'streaming')
    return "The camera's screen stays dark while the webcam runs; Stop turns it back on. A press of the camera's shutter button takes a photo, and the picture pauses for about 4 seconds. When you are done, select Stop, then unplug the camera and close this tab. If you close this tab first, the webcam keeps running for OBS: open EPM2Mod again and select Stop."
  return ''
}

/** States the page marks as a problem to act on. */
export const alarming = (s: WebcamState) => s.status === 'waiting' || s.status === 'error' || s.warning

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
        obsSeen: state.obsSeen || (action.viewers ?? 0) > 0,
        warning: action.warning ?? false,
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
    case 'deviceFailed':
      return { ...state, device: { ...state.device, status: 'error', error: action.error, pending: false } }
  }
}

/** Where a going request leads. */
const target = (s: WebcamState) => (s.device.status === 'turning-on' ? 'on' : 'off')
