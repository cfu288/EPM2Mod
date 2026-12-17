// The webcam setup as a table (state-machine review, section 9): every declared state × every declared event has a
// row here, so a new state or event cannot land without its expected screen. Server snapshots are the external events.
import { describe, expect, it } from 'vitest'
import { initialSetup, reduceSetup, screen, type Screen, type SetupAction, type SetupState } from './setupFlow'

type Event = (s: SetupState) => SetupAction
const snap = (s: SetupState, status: SetupState['device']['status'], menubar = s.menubar, error = '') =>
  ({ type: 'device', status, error, macos: 15, menubar }) as const
const camera = (on: boolean, status: SetupState['check']['status'] = '', problem = '') =>
  ({ type: 'server', check: { status, error: problem ? 'x' : '', problem }, camera: on }) as const

/** The events: server snapshots that change one live fact, and the user's presses. */
const EVENTS = {
  unplug: () => camera(false),
  plug: () => camera(true),
  checkOk: () => camera(true, 'ok'),
  wrongFirmware: () => camera(true, 'error', 'firmware'),
  extOn: (s) => snap(s, 'on'),
  extOff: (s) => snap(s, 'off'),
  extEarlier: (s) => snap(s, 'update'),
  extRestart: (s) => snap(s, 'restart'),
  menubarStopped: (s) => snap(s, s.device.status, 'stopped'),
  menubarOn: (s) => snap(s, s.device.status, 'on'),
  pressAllow: () => ({ type: 'deviceTurn' }),
  pressMenubar: () => ({ type: 'menubarTurn' }),
} satisfies Record<string, Event>

const at = (...actions: ((s: SetupState) => SetupAction)[]) =>
  actions.reduce<SetupState>((s, a) => reduceSetup(s, a(s)), initialSetup)
const e = EVENTS

/** The states, each reached from the start by its events. */
const STATES = {
  connect: at(e.extOff, e.unplug),
  checking: at(e.extOff, e.plug, () => ({ type: 'check', auto: true })),
  firmware: at(e.extOff, e.wrongFirmware),
  allow: at(e.extOff, e.checkOk),
  approve: at(e.extOff, e.checkOk, e.pressAllow),
  update: at(e.menubarOn, e.extEarlier, e.checkOk),
  updating: at(e.menubarOn, e.extEarlier, e.checkOk, e.pressAllow),
  restart: at(e.extRestart, e.checkOk),
  menubar: at(e.extOn, e.checkOk),
  menubarStopped: at(e.menubarStopped, e.extOn, e.checkOk),
  done: at(e.menubarOn, e.extOn),
} satisfies Record<string, SetupState>

/** Each state's screen, then the screen after each event in the order of EVENTS. A press the server has not answered
 * keeps its screen (approve, updating); step 1 comes first whenever the camera is not checked, and the done screen
 * needs only the camera allowed and the menu bar app running. */
const TABLE: Record<string, Screen[]> = {
  connect: [
    'connect',
    'connect',
    'connect',
    'allow',
    'firmware',
    'connect',
    'connect',
    'connect',
    'connect',
    'connect',
    'connect',
    'connect',
    'connect',
  ],
  checking: [
    'checking',
    'checking',
    'checking',
    'allow',
    'firmware',
    'checking',
    'checking',
    'checking',
    'checking',
    'checking',
    'checking',
    'checking',
    'checking',
  ],
  firmware: [
    'firmware',
    'connect',
    'connect',
    'allow',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
  ],
  allow: [
    'allow',
    'connect',
    'connect',
    'allow',
    'firmware',
    'menubar',
    'allow',
    'update',
    'restart',
    'allow',
    'allow',
    'approve',
    'allow',
  ],
  approve: [
    'approve',
    'connect',
    'connect',
    'approve',
    'firmware',
    'menubar',
    'approve',
    'approve',
    'restart',
    'approve',
    'approve',
    'approve',
    'approve',
  ],
  update: [
    'update',
    'connect',
    'connect',
    'update',
    'firmware',
    'done',
    'allow',
    'update',
    'restart',
    'update',
    'update',
    'updating',
    'update',
  ],
  updating: [
    'updating',
    'connect',
    'connect',
    'updating',
    'firmware',
    'done',
    'updating',
    'updating',
    'restart',
    'updating',
    'updating',
    'updating',
    'updating',
  ],
  restart: [
    'restart',
    'connect',
    'connect',
    'restart',
    'firmware',
    'menubar',
    'allow',
    'update',
    'restart',
    'restart',
    'restart',
    'restart',
    'restart',
  ],
  menubar: [
    'menubar',
    'connect',
    'connect',
    'menubar',
    'firmware',
    'menubar',
    'allow',
    'update',
    'restart',
    'menubar-stopped',
    'done',
    'menubar',
    'menubar',
  ],
  menubarStopped: [
    'menubar-stopped',
    'connect',
    'connect',
    'menubar-stopped',
    'firmware',
    'menubar-stopped',
    'allow',
    'update',
    'restart',
    'menubar-stopped',
    'done',
    'menubar-stopped',
    'menubar',
  ],
  done: [
    'done',
    'done',
    'done',
    'done',
    'done',
    'done',
    'connect',
    'connect',
    'connect',
    'connect',
    'done',
    'done',
    'connect',
  ],
}

describe('the webcam setup: every state × every event', () => {
  for (const [name, state] of Object.entries(STATES))
    it(name, () => {
      const got = Object.values(EVENTS).map((event) => screen(reduceSetup(state, event(state))))
      const row = TABLE[name] ?? []
      expect([screen(state), got]).toEqual([row[0], row.slice(1)])
    })
  it('has a row for every state, and a cell for every event', () => {
    expect(Object.keys(TABLE).sort()).toEqual(Object.keys(STATES).sort())
    for (const row of Object.values(TABLE)) expect(row).toHaveLength(Object.keys(EVENTS).length + 1)
  })
})

/** Server snapshots: one answer of each poll (`GET /api/webcam`, `GET /api/camera-device`). */
const SNAPSHOTS: SetupAction[][] = []
for (const check of [camera(false), camera(true), camera(true, 'ok'), camera(true, 'error', 'firmware')])
  for (const status of ['off', 'on', 'update', 'restart', 'error'] as const)
    for (const menubar of ['off', 'on', 'stopped'] as const)
      SNAPSHOTS.push([
        check,
        { type: 'device', status, error: status === 'error' ? 'failed: x' : '', macos: 15, menubar },
      ])

describe('the setup screen depends only on the latest server snapshot (review section 9, item 2)', () => {
  it('for every pair of snapshots', () => {
    for (const first of SNAPSHOTS)
      for (const last of SNAPSHOTS) {
        const fresh = screen(last.reduce(reduceSetup, initialSetup))
        const after = screen([...first, ...last].reduce(reduceSetup, initialSetup))
        expect([first, last, after]).toEqual([first, last, fresh])
      }
  })
})
