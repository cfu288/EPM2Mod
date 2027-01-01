// The calls of `epm2mod serve` (cli/src/epm2mod/serve.py). Each carries the token of the page's address (#token=...).

export interface Build {
  name: string
  what: string
  sha256: string | null
  /** Its version, and what it reads from a look pack (`Firmware` in packages/ui). */
  label: string
  level: number
}

export interface Card {
  path: string
  name: string
  size: number
  free: number
  /** The card's name, size, free space and folder, for a list. */
  label: string
  /** The card looks like an Olympus camera's card: Olympus folders or EPM2Mod files on it. */
  camera: boolean
  /** The version of EPM2Mod in its update file, or null. */
  firmware: string | null
  /** The 12 entries of its look pack: null without one, [] for one that this app cannot read. */
  looks: HeldLook[] | null
}

/** An ART entry of the look pack on a card (`App.looks_in` in cli/src/epm2mod/serve.py). */
export interface HeldLook {
  /** The name of its film simulation, or null: the entry keeps its Olympus art filter. */
  film: string | null
  /** What names it in a choice: a film id, `olympus`, or `own-…` for one that is not in the film records. */
  choice: string
  /** The record of an `own-…` choice, base64; else null. */
  record: string | null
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

/** The webcam's state (`camwebcam.Controller.state`, `GET /api/webcam`): what the setup reads of it. */
export interface WebcamServer {
  /** `unavailable` where this copy cannot drive a camera; else the session's state. */
  status: string
  error: string
  /** The setup's camera check. */
  check?: import('./setupFlow').Check
  /** The firmware date the webcam needs, and whether this installer writes it. */
  firmware?: { need: string; installer: boolean }
  /** An E-PM2 in USB mode MTP is on the bus (the Mac app). */
  camera?: boolean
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
  /** The firmware is the one with Disable IBIS. */
  no_stabilizer: boolean
  /** The new name of the look pack that was on the card, when it holds LUTs that the new one lacks; else null. */
  kept: string | null
}

export interface MakeOptions {
  noStabilizer?: boolean
  /** The version of the camera that a look pack alone is for. */
  cameraFirmware?: string
}

/** Which files of each photo the tether keeps. */
export type Keep = 'both' | 'jpeg' | 'raw'

/** A tether run (`camtether.Tether.state`), or idle with the suggested folder. */
export interface TetherState {
  /** The connected camera runs a build with tethered shooting, or a run goes (`App.tether_supported`). */
  supported?: boolean
  /** The connected camera's build label: null no camera or not read yet, '' none (Olympus's firmware). */
  label?: string | null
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

/** The camera for video apps and the menu bar app (`camdevice.Device.state`, `GET /api/camera-device`). */
export interface DeviceServer {
  status: import('./setupFlow').DeviceStatus
  error: string
  macos: number
  menubar?: import('./setupFlow').MenubarStatus
  /** macOS runs the camera of another copy of EPM2Mod. */
  update?: boolean
}

function token() {
  const values = new URLSearchParams(window.location.hash.slice(1)).getAll('token')
  const value = values[0] ?? ''
  return values.length === 1 && /^[A-Za-z0-9_-]+$/.test(value) ? value : ''
}

// Share a pending read across polling timers and components. Never reuse a read after a write.
const reads = new Map<string, Promise<unknown>>()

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
  if (init?.method === 'POST') {
    reads.clear()
    return (await (await call(path, init)).json()) as T
  }
  const pending = reads.get(path)
  if (pending) return pending as Promise<T>
  const request = call(path, init).then((response) => response.json() as Promise<T>)
  reads.set(path, request)
  try {
    return await request
  } finally {
    if (reads.get(path) === request) reads.delete(path)
  }
}

export const api = {
  build: () => json<Build>('/api/build'),
  cards: () => json<Card[]>('/api/cards'),
  make: (firmware: Firmware, choices: string[], card: string | null, options: MakeOptions = {}) =>
    json<Job>('/api/make', {
      method: 'POST',
      body: JSON.stringify({
        firmware,
        choices,
        card,
        no_stabilizer: options.noStabilizer ?? false,
        camera_firmware: options.cameraFirmware,
      }),
    }),
  job: () => json<Job | null>('/api/job'),
  zip: async () => (await call('/api/zip')).blob(),
  tether: () => json<TetherState>('/api/tether'),
  tetherStart: (folder: string, only: Keep) =>
    json<TetherState>('/api/tether/start', { method: 'POST', body: JSON.stringify({ folder, only }) }),
  tetherShoot: () => json<TetherState>('/api/tether/shoot', { method: 'POST' }),
  tetherStop: () => json<TetherState>('/api/tether/stop', { method: 'POST' }),
  /** Show the run's folder in the system's file manager. */
  openFolder: () => json<{ ok: boolean }>('/api/tether/open', { method: 'POST' }),
  /** When the system has a folder dialog (macOS), open it and return the folder picked ('' when cancelled). */
  chooseFolder: () => json<{ folder: string }>('/api/tether/choose', { method: 'POST' }),
  ping: () => call('/api/ping'),
  quit: () => call('/api/quit', { method: 'POST' }),
  webcam: () => json<WebcamServer>('/api/webcam'),
  /** Check the camera and its firmware for the setup. */
  webcamAction: (action: 'check') =>
    json<WebcamServer>('/api/webcam', { method: 'POST', body: JSON.stringify({ action }) }),
  device: () => json<DeviceServer>('/api/camera-device'),
  /** Add the camera to video apps, open System Settings where the user allows it, turn the menu bar app on, or
   * remove the webcam (the menu bar app and the camera). */
  deviceAction: (action: 'on' | 'settings' | 'menubar-on' | 'remove') =>
    json<DeviceServer>('/api/camera-device', { method: 'POST', body: JSON.stringify({ action }) }),
}
