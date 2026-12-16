// The webcam setup's state, as one reducer: the page renders it and sends actions; the server calls stay in the
// component. Three steps: check the camera, allow it in macOS, turn on the menu bar app
// (experiments/2026-12-16-menubar/DESIGN.md). The webcam itself runs from the menu bar app.

/** The switch of the camera "EPM2Mod E-PM2" for video apps (`camdevice.Device`, cli/src/epm2mod). */
export type DeviceStatus = 'unavailable' | 'move' | 'off' | 'turning-on' | 'waiting' | 'on' | 'turning-off' | 'error'

/** The menu bar app: `approval` when the user turned it off under Login Items. */
export type MenubarStatus = 'unavailable' | 'off' | 'on' | 'approval' | 'turning-on' | 'error'

export interface DeviceState {
  status: DeviceStatus
  error: string
  /** The macOS major version: where System Settings asks for the approval. */
  macos: number
  /** The page has sent a press that the server's answers do not show yet. */
  pending?: boolean
}

/** The setup's camera check (`camwebcam.Controller.check`): status '' until it runs. */
export interface Check {
  status: '' | 'checking' | 'ok' | 'error'
  error: string
  /** `firmware`: the camera needs other firmware; `no-camera`: none found. */
  problem: string
}

export interface SetupState {
  check: Check
  /** The firmware date the webcam needs, and whether this installer writes it. */
  firmware: { need: string; installer: boolean }
  device: DeviceState
  menubar: MenubarStatus
  menubarError: string
  /** The user closed this copy of the app to open the one in Applications (`move`) or a new download (`replace`). */
  closed: '' | 'move' | 'replace'
}

export type SetupAction =
  | { type: 'server'; check: Check; firmware?: SetupState['firmware'] }
  | { type: 'check' }
  | { type: 'device'; status: DeviceStatus; error: string; macos: number; menubar?: MenubarStatus }
  | { type: 'deviceTurn' }
  | { type: 'deviceFailed'; error: string }
  | { type: 'menubarTurn' }
  | { type: 'menubarFailed'; error: string }
  | { type: 'closed'; kind: 'move' | 'replace' }

export const initialSetup: SetupState = {
  check: { status: '', error: '', problem: '' },
  firmware: { need: '', installer: false },
  device: { status: 'unavailable', error: '', macos: 0 },
  menubar: 'unavailable',
  menubarError: '',
  closed: '',
}

/** The webcam is set up on this Mac: the camera is allowed and the menu bar app is on. */
export const setUp = (s: Pick<SetupState, 'device' | 'menubar'>) => s.device.status === 'on' && s.menubar === 'on'

/** macOS refused this copy of the app (code signature or validation): only a new copy helps. */
export const needsNewCopy = (s: SetupState) =>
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

/** The screens, one per state. */
export type Screen =
  | 'unavailable'
  | 'closed'
  | 'connect'
  | 'checking'
  | 'firmware'
  | 'check-problem'
  | 'move'
  | 'new-copy'
  | 'approve'
  | 'ext-problem'
  | 'allow'
  | 'menubar'
  | 'menubar-approval'
  | 'menubar-problem'
  | 'done'

/** The screen for the state: the first that applies wins. */
export function screen(s: SetupState): Screen {
  if (s.closed) return 'closed'
  if (setUp(s)) return 'done'
  if (s.device.status === 'unavailable') return 'unavailable'
  // step 1: the camera and its firmware
  if (s.check.status === 'checking') return 'checking'
  if (s.check.status === 'error') return s.check.problem === 'firmware' ? 'firmware' : 'check-problem'
  if (s.check.status !== 'ok') return 'connect'
  // step 2: the camera in macOS
  if (s.device.status === 'move') return 'move'
  if (needsNewCopy(s)) return 'new-copy'
  if (['turning-on', 'waiting'].includes(s.device.status)) return 'approve'
  if (s.device.status === 'error') return 'ext-problem'
  if (s.device.status !== 'on') return 'allow'
  // step 3: the menu bar app
  if (s.menubar === 'approval') return 'menubar-approval'
  if (s.menubar === 'error') return 'menubar-problem'
  return 'menubar'
}

/** The step a screen belongs to, 1 to 3; 0 for none. */
export function step(view: Screen): number {
  if (['connect', 'checking', 'firmware', 'check-problem'].includes(view)) return 1
  if (['move', 'new-copy', 'approve', 'ext-problem', 'allow'].includes(view)) return 2
  if (['menubar', 'menubar-approval', 'menubar-problem'].includes(view)) return 3
  return 0
}

/** The one line that says what is happening and what to do. */
export function line(s: SetupState): string {
  switch (screen(s)) {
    case 'unavailable':
      return 'The webcam works in EPM2Mod on a Mac with macOS 13 or later.'
    case 'closed':
      return s.closed === 'move'
        ? 'EPM2Mod is closed. Next: finish moving it.'
        : 'EPM2Mod is closed. Next: get a new copy.'
    case 'connect':
      return 'Connect your camera to this Mac.'
    case 'checking':
      return 'Checking the camera…'
    case 'firmware':
      return s.firmware.need
        ? `This camera needs the webcam firmware: EPM2Mod ${s.firmware.need} or later.`
        : 'This camera needs the webcam firmware.'
    case 'check-problem':
      return problemParts(s.check.error)[0]
    case 'move':
      return 'To use the camera in video apps, move EPM2Mod to your Applications folder.'
    case 'new-copy':
      return 'Your Mac did not accept this copy of EPM2Mod. Get a new copy.'
    case 'approve':
      return 'Allow the camera EPM2Mod E-PM2 on your Mac.'
    case 'ext-problem':
      return deviceProblem(s.device.error)
    case 'allow':
      return 'Allow the camera EPM2Mod E-PM2 for your video apps. Your Mac asks for your approval once.'
    case 'menubar':
      return 'The webcam runs from the menu bar, so you can use it without opening EPM2Mod.'
    case 'menubar-approval':
      return 'EPM2Mod Webcam is disabled in System Settings.'
    case 'menubar-problem':
      return `${plain(s.menubarError.replace(/^failed:\s*/i, ''))} Select Try again.`
    case 'done':
      return 'The webcam is in your menu bar. Choose EPM2Mod E-PM2 in any video app.'
  }
}

/** Screens the page marks as a problem to act on. */
export const alarming = (s: SetupState) =>
  ['firmware', 'check-problem', 'new-copy', 'ext-problem', 'menubar-approval', 'menubar-problem'].includes(screen(s))

/** A server sentence "cause: what to do" as a short line and the steps under it; no colon: the line alone. */
export function problemParts(error: string): [string, string] {
  const text = plain(error)
  const at = text.indexOf(': ')
  if (at < 0) return [text, '']
  const rest = text.slice(at + 2)
  return [`${text.slice(0, at)}.`, rest.charAt(0).toUpperCase() + rest.slice(1)]
}

/** The server's sentence without the camera's raw values or the helper's notes in brackets, with a capital and a full stop. */
export function plain(error: string): string {
  const text = error.replace(/\s*\([^()]*(?:0x[0-9A-Fa-f]+|ImageCaptureCore)[^()]*\)/g, '').trim()
  const first = text.charAt(0).toUpperCase() + text.slice(1)
  return /[.!?]$/.test(first) ? first : `${first}.`
}

export function reduceSetup(state: SetupState, action: SetupAction): SetupState {
  switch (action.type) {
    case 'server':
      // a press the server has not seen yet stays "checking" until the server says otherwise
      if (state.check.status === 'checking' && action.check.status === '') return state
      return { ...state, check: action.check, firmware: action.firmware ?? state.firmware }
    case 'check':
      return state.check.status === 'checking'
        ? state
        : { ...state, check: { status: 'checking', error: '', problem: '' } }
    case 'device': {
      const menubar =
        state.menubar === 'turning-on' && action.menubar === 'off' ? state.menubar : (action.menubar ?? state.menubar)
      // a press the server has not seen yet stays as pressed until the server answers with the request going
      if (state.device.pending && action.status === 'off')
        return { ...state, menubar, device: { ...state.device, macos: action.macos } }
      return { ...state, menubar, device: { status: action.status, error: action.error, macos: action.macos } }
    }
    case 'deviceTurn':
      if (!['off', 'error', 'waiting'].includes(state.device.status)) return state
      return { ...state, device: { ...state.device, status: 'turning-on', error: '', pending: true } }
    case 'deviceFailed':
      return { ...state, device: { ...state.device, status: 'error', error: action.error, pending: false } }
    case 'menubarTurn':
      return { ...state, menubar: 'turning-on', menubarError: '' }
    case 'menubarFailed':
      return { ...state, menubar: 'error', menubarError: action.error }
    case 'closed':
      return { ...state, closed: action.kind }
  }
}
