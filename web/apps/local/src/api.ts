// The calls of `epm2mod serve` (cli/src/epm2mod/serve.py). Each carries the token of the page's address (#token=...).

export interface Build {
  name: string
  what: string
  sha256: string | null
}

export interface Card {
  path: string
  name: string
  size: number
  free: number
  /** The card's name, size, free space and folder, for a list. */
  label: string
}

/** EPM2Mod, Olympus's original firmware (the way back), or only the film file for a camera that runs EPM2Mod. */
export type Firmware = 'epm2mod' | 'original' | 'films'

/** A step on the camera after the files are made (cli/src/epm2mod/camera_steps.py). */
export interface CameraStep {
  /** What the step does, for example `flash` or `load-films`. */
  id: string
  text: string
}

/** What an ART slot holds after Load Looks (`Outcome.slots` in cli/src/epm2mod/pipeline.py). */
export interface ArtSlot {
  /** The slot, 1 to 12. */
  art: number
  /** Its Olympus art filter. */
  entry: string
  /** The name of its film simulation, or null if it keeps its Olympus art filter. */
  film: string | null
}

/** The webcam's state (`camwebcam.Controller.state`, `GET /api/webcam`). */
export interface WebcamServer {
  status: import('./webcamFlow').Status
  error: string
  fps: number
  /** Programs reading the stream now, other than the app's own preview and the camera for calls. */
  viewers: number
  /** The camera for Zoom, Meet and FaceTime reading the stream now. */
  calls: number
  /** The stream's server for OBS (`/stream.mjpg` a Media Source, `/` a Browser Source). */
  address: string
  /** `firmware` when the camera needs other firmware, else empty. */
  problem: string
  /** The firmware date the webcam needs, and whether this installer writes it. */
  firmware: { need: string; installer: boolean }
  /** The camera's heat warning is on. */
  warning: boolean
  /** No new frame for over a second while streaming: a photo, or a restart of the recording. */
  paused?: boolean
  /** Why the last session stopped: `no app` when the last app closed the camera. */
  ended?: string
  /** The size of the running session, or of the next one. */
  width?: 1920 | 1280 | 640
}

export interface Job {
  job: number
  firmware: Firmware
  lines: string[]
  /** The last step of the build that ended, 0 to `steps`. */
  step: number
  steps: number
  done: boolean
  error: string | null
  sha256: string | null
  /** The card the files went to, or null for a zip. */
  card: string | null
  /** The files made, by their path on the card. */
  files: string[]
  /** The steps on the camera, when the job is done. */
  camera_steps: CameraStep[]
  /** The 12 ART slots, when the job is done and wrote a look pack; else none. */
  slots: ArtSlot[]
}

/** Which files of each photo the tether keeps. */
export type Keep = 'both' | 'jpeg' | 'raw'

/** A tether run (`camtether.Tether.state`), or idle with the suggested folder. */
export interface TetherState {
  /** False where tethering is not offered (it runs on macOS only); only an idle state carries it. */
  available?: boolean
  status: 'idle' | 'waiting' | 'connected' | 'reconnecting' | 'stopped' | 'failed'
  folder: string
  only: Keep
  /** While waiting: why the camera is not there yet; after a failure: what went wrong. */
  error?: string | null
  /** Photos and files received in this run. */
  photos?: number
  files?: number
  /** Which files the camera saves for a photo, once connected. */
  camera_saves?: Keep | null
  /** New photo files of a type that Files to keep leaves out. */
  skipped?: number
  /** The last of them. */
  last_skipped?: string | null
  /** The path of the last file written. */
  last?: string | null
  /** Photos asked for from the computer and not taken yet. */
  shots_waiting?: number
  /** While reconnecting: the seconds left before the run gives up. */
  wait_left?: number | null
}

/** The camera for Zoom, Meet and FaceTime (`camdevice.Device.state`, `GET /api/camera-device`). */
export interface DeviceServer {
  status: import('./webcamFlow').DeviceStatus
  error: string
  macos: number
}

const token = () => new URLSearchParams(window.location.hash.slice(1)).get('token') ?? ''

async function call(path: string, init: RequestInit = {}): Promise<Response> {
  const response = await fetch(path, {
    ...init,
    headers: { 'X-EPM2-Token': token(), ...(init.body ? { 'Content-Type': 'application/json' } : {}) },
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string } | null
    throw new Error(body?.error ?? `${String(response.status)} ${response.statusText}`)
  }
  return response
}

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  return (await (await call(path, init)).json()) as T
}

export const api = {
  build: () => json<Build>('/api/build'),
  cards: () => json<Card[]>('/api/cards'),
  make: (firmware: Firmware, choices: string[], card: string | null, noStabilizer = false) =>
    json<Job>('/api/make', {
      method: 'POST',
      body: JSON.stringify({ firmware, choices, card, no_stabilizer: noStabilizer }),
    }),
  job: () => json<Job | null>('/api/job'),
  zip: async () => (await call('/api/zip')).blob(),
  tether: () => json<TetherState>('/api/tether'),
  tetherStart: (folder: string, only: Keep) =>
    json<TetherState>('/api/tether/start', { method: 'POST', body: JSON.stringify({ folder, only }) }),
  tetherShoot: () => json<TetherState>('/api/tether/shoot', { method: 'POST' }),
  tetherStop: () => json<TetherState>('/api/tether/stop', { method: 'POST' }),
  /** When the system has a folder dialog (macOS), open it and return the folder picked ('' when cancelled). */
  /** Show the run's folder in the system's file manager. */
  openFolder: () => json<{ ok: boolean }>('/api/tether/open', { method: 'POST' }),
  chooseFolder: () => json<{ folder: string }>('/api/tether/choose', { method: 'POST' }),
  ping: () => call('/api/ping'),
  quit: () => call('/api/quit', { method: 'POST' }),
  webcam: () => json<WebcamServer>('/api/webcam'),
  webcamAction: (action: 'start' | 'stop' | 'size', width: number) =>
    json<WebcamServer>('/api/webcam', { method: 'POST', body: JSON.stringify({ action, width }) }),
  device: () => json<DeviceServer>('/api/camera-device'),
  /** Switch the camera for calls on or off, or open System Settings where the user allows it. */
  deviceAction: (action: 'on' | 'off' | 'settings') =>
    json<DeviceServer>('/api/camera-device', { method: 'POST', body: JSON.stringify({ action }) }),
}
