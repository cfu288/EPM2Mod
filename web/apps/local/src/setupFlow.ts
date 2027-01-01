// The webcam setup's state, as one reducer: the page renders it and sends actions; the server calls stay in the
// component. Three steps: check the camera, turn on the menu bar app, allow the camera in macOS
// (docs/dev/local-app.md). The webcam itself runs from the menu bar app. Each step follows the
// live state: the camera on the bus, the camera's build in macOS, the menu bar app running.

/** The switch of the camera "EPM2Mod E-PM2" for video apps (`camdevice.Device`, cli/src/epm2mod). */
export type DeviceStatus =
  | 'unavailable'
  | 'move'
  | 'off'
  | 'turning-on'
  | 'waiting'
  | 'on'
  | 'update'
  | 'updating'
  | 'restart'
  | 'turning-off'
  | 'error'

/** The menu bar app: `on` running, `stopped` a login item that is not running, `approval` when the user turned it off
 * under Login Items. */
export type MenubarStatus = 'unavailable' | 'off' | 'on' | 'stopped' | 'approval' | 'turning-on' | 'error'

export interface DeviceState {
  status: DeviceStatus
  error: string
  /** The macOS major version: where System Settings asks for the approval. */
  macos: number
  /** macOS runs the camera of another copy of EPM2Mod. */
  update?: boolean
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
  /** The camera is on the bus in USB mode MTP (`GET /api/webcam`'s `camera`). */
  camera: boolean
  /** The user has pressed a step's button in this setup: until then, steps found done are named as done. */
  pressed: boolean
}

export type SetupAction =
  | { type: 'server'; check: Check; firmware?: SetupState['firmware']; camera?: boolean }
  | { type: 'check'; auto?: boolean }
  | { type: 'device'; status: DeviceStatus; error: string; macos: number; menubar?: MenubarStatus; update?: boolean }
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
  camera: false,
  pressed: false,
}

/** The webcam is set up on this Mac: the camera is allowed and the menu bar app is on. */
export const setUp = (s: Pick<SetupState, 'device' | 'menubar'>) => s.device.status === 'on' && s.menubar === 'on'

const RESTART = 'Restart your Mac to finish adding the EPM2Mod E-PM2 camera, then reopen EPM2Mod.'

/** The webcam was set up on this Mac (the menu bar app is a login item and the camera is in macOS), whatever needs
 * doing now: the first screen shows it set up, with what is left. */
export const installed = (d: { status: DeviceStatus; menubar?: MenubarStatus }) =>
  ['on', 'stopped'].includes(d.menubar ?? 'off') &&
  ['on', 'update', 'updating', 'restart', 'turning-on', 'waiting', 'error'].includes(d.status)

/** What the set-up webcam's card says about the latest state, and the button that fixes it; no button when all is
 * well or the fix runs by itself. */
export function webcamCardState(device: {
  status: DeviceStatus
  error: string
  menubar?: MenubarStatus
  update?: boolean
}): { line: string; action?: 'on' | 'menubar-on' | 'setup' } {
  if (device.status === 'restart') return { line: RESTART }
  if (device.status === 'updating') return { line: 'Updating the EPM2Mod E-PM2 camera to this copy of EPM2Mod…' }
  if (device.status === 'update')
    return { line: 'This Mac still uses the camera from an earlier copy of EPM2Mod.', action: 'on' }
  if (device.status === 'error') return { line: deviceProblem(device.error, device.update), action: 'on' }
  if (device.status === 'turning-on' || device.status === 'waiting')
    return { line: 'Allow the EPM2Mod E-PM2 camera on your Mac to continue.', action: 'setup' }
  if (device.menubar === 'stopped') return { line: 'The menu bar app is not running.', action: 'menubar-on' }
  return {
    line: 'Use them from the camera icon in the menu bar. In video apps, select EPM2Mod E-PM2.',
  }
}

/** macOS refused this copy of the app (code signature or validation): only a new copy helps. */
export const needsNewCopy = (s: SetupState) =>
  s.device.status === 'error' && /OSSystemExtensionError (8|9)\b/.test(s.device.error)

/** A refusal from macOS in plain words, with what to do. The codes are those of `OSSystemExtensionError`. */
export function deviceProblem(error: string, update = false): string {
  const code = /OSSystemExtensionError (\d+)/.exec(error)?.[1]
  if (update && (code === '3' || code === '4'))
    return 'This Mac still uses the camera from an earlier copy of EPM2Mod. Select Try again to update it.'
  switch (code) {
    case undefined:
      return `${plain(error.replace(/^failed:\s*/i, ''))} Select Try again.`
    case '3':
    case '4':
      return 'Your Mac did not find the webcam in this copy of EPM2Mod. Open EPM2Mod from the Applications folder, then select Try again.'
    case '8':
    case '9':
      return 'Your Mac did not accept this copy of EPM2Mod. Get a new copy:'
    case '10':
      return "Your Mac's settings do not allow added webcams. On a Mac from your work or school, its administrator decides this."
    case '11':
    case '12':
      return 'The request was cancelled. Select Try again.'
    case '13':
      return 'Your Mac needs your password. Select Try again, and give it when asked.'
    default:
      return `The webcam could not be added (macOS error ${code}). Restart your Mac, then select Try again.`
  }
}

/** Why macOS did not remove the webcam. A cancelled request and a missing password read the same as when adding it. */
export function removalProblem(error: string): string {
  const code = /OSSystemExtensionError (\d+)/.exec(error)?.[1]
  if (code === '11' || code === '12' || code === '13') return deviceProblem(error)
  return `Your Mac did not remove the webcam${code ? ` (macOS error ${code})` : ''}. Select Try again.`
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
  | 'update'
  | 'updating'
  | 'restart'
  | 'ext-problem'
  | 'allow'
  | 'menubar'
  | 'menubar-stopped'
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
  // step 2: the menu bar app, which has tethering also on a Mac that allows no added camera
  if (s.device.status === 'move') return 'move'
  if (s.menubar === 'stopped') return 'menubar-stopped'
  if (s.menubar === 'approval') return 'menubar-approval'
  if (s.menubar === 'error') return 'menubar-problem'
  if (s.menubar !== 'on') return 'menubar'
  // step 3: the camera in macOS
  if (needsNewCopy(s)) return 'new-copy'
  if (['turning-on', 'waiting'].includes(s.device.status)) return 'approve'
  if (['update', 'updating', 'restart'].includes(s.device.status)) return s.device.status as Screen
  if (s.device.status === 'error') return 'ext-problem'
  return 'allow'
}

/** The step a screen belongs to, 1 to 3; 0 for none. */
export function step(view: Screen): number {
  if (['connect', 'checking', 'firmware', 'check-problem'].includes(view)) return 1
  if (['move', 'menubar', 'menubar-stopped', 'menubar-approval', 'menubar-problem'].includes(view)) return 2
  if (['new-copy', 'approve', 'update', 'updating', 'restart', 'ext-problem', 'allow'].includes(view)) return 3
  return 0
}

/** The page checks the camera by itself: the camera has come onto the bus and no check has run since. */
export const autoCheck = (s: SetupState) => screen(s) === 'connect' && s.camera

/** The setup opened on a later step: the steps found done, named so the user knows why the list starts there. */
export function resumed(s: SetupState): string {
  if (s.pressed) return ''
  const now = step(screen(s))
  return now === 2
    ? 'Step 1 is complete: the camera is connected and has the webcam firmware.'
    : now === 3
      ? 'Steps 1 and 2 are already complete on this Mac.'
      : ''
}

/** The one line that says what is happening and what to do. */
export function line(s: SetupState): string {
  switch (screen(s)) {
    case 'unavailable':
      return 'The webcam and tethering work in EPM2Mod on a Mac with macOS 13 or later.'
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
      return 'To continue, move EPM2Mod to your Applications folder.'
    case 'new-copy':
      return 'Your Mac did not accept this copy of EPM2Mod. Get a new copy.'
    case 'approve':
      return 'Allow the camera EPM2Mod E-PM2 on your Mac.'
    case 'update':
      return 'This Mac still uses the camera from an earlier copy of EPM2Mod. Update it to this copy.'
    case 'updating':
      return 'Updating the EPM2Mod E-PM2 camera…'
    case 'restart':
      return RESTART
    case 'ext-problem':
      return deviceProblem(s.device.error, s.device.update)
    case 'allow':
      return 'Allow the camera EPM2Mod E-PM2 for your video apps. Your Mac asks for your approval once.'
    case 'menubar':
      return 'The webcam and tethering run from the menu bar, so you can use them without opening EPM2Mod.'
    case 'menubar-stopped':
      return 'The menu bar app is enabled but not running. Start it to use the webcam and tethering.'
    case 'menubar-approval':
      return 'EPM2Mod Webcam is disabled in System Settings.'
    case 'menubar-problem':
      return `${plain(s.menubarError.replace(/^failed:\s*/i, ''))} Select Try again.`
    case 'done':
      return 'Use the webcam and tethering from the camera icon in the menu bar.'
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
      if (state.check.status === 'checking' && action.check.status === '')
        return { ...state, camera: action.camera ?? state.camera }
      return {
        ...state,
        check: action.check,
        firmware: action.firmware ?? state.firmware,
        camera: action.camera ?? state.camera,
      }
    case 'check':
      return state.check.status === 'checking'
        ? state
        : {
            ...state,
            check: { status: 'checking', error: '', problem: '' },
            pressed: state.pressed || !action.auto,
          }
    case 'device': {
      const menubar =
        state.menubar === 'turning-on' && ['off', 'stopped'].includes(action.menubar ?? '')
          ? state.menubar
          : (action.menubar ?? state.menubar)
      // a press the server has not seen yet stays as pressed until the server answers with the request going
      if (state.device.pending && ['off', 'update'].includes(action.status))
        return { ...state, menubar, device: { ...state.device, macos: action.macos } }
      return {
        ...state,
        menubar,
        device: { status: action.status, error: action.error, macos: action.macos, update: action.update },
      }
    }
    case 'deviceTurn': {
      if (!['off', 'error', 'waiting', 'update'].includes(state.device.status)) return state
      const status = state.device.status === 'update' || state.device.update ? 'updating' : 'turning-on'
      return { ...state, pressed: true, device: { ...state.device, status, error: '', pending: true } }
    }
    case 'deviceFailed':
      return { ...state, device: { ...state.device, status: 'error', error: action.error, pending: false } }
    case 'menubarTurn':
      return { ...state, pressed: true, menubar: 'turning-on', menubarError: '' }
    case 'menubarFailed':
      return { ...state, menubar: 'error', menubarError: action.error }
    case 'closed':
      return { ...state, closed: action.kind }
  }
}
