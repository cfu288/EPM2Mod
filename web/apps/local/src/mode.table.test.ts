// The app mode as a table (state-machine review, section 9): every state × every declared event has its expected mode.
import { describe, expect, it } from 'vitest'
import { initialMode, reduceMode, type Mode, type ModeAction, type ModeState } from './mode'

const EVENTS = {
  probe: { type: 'probe', webcamHere: true, suggest: '' },
  probeWriting: { type: 'probe', webcamHere: true, suggest: '', writing: 'firmware' },
  reloadLooksWriting: { type: 'probe', webcamHere: true, suggest: '', writing: 'looks' },
  chooseFirmware: { type: 'choose', mode: 'firmware' },
  chooseLooks: { type: 'choose', mode: 'looks' },
  chooseWebcam: { type: 'choose', mode: 'webcam' },
  openLooks: { type: 'open', mode: 'looks' },
  openWebcam: { type: 'open', mode: 'webcam' },
  home: { type: 'home' },
  setupDone: { type: 'setupDone' },
  firmwareForWebcam: { type: 'firmwareForWebcam' },
  lockBusy: { type: 'lock', why: 'busy' },
  setUp: { type: 'suggest', suggest: 'set-up' },
  pingOk: { type: 'ping', ok: true },
  pingFails: { type: 'ping', ok: false },
} satisfies Record<string, ModeAction>

const run = (...actions: ModeAction[]) => actions.reduce(reduceMode, initialMode)
const e = EVENTS
const STATES = {
  loading: initialMode,
  chooser: run(e.probe),
  firmware: run(e.probe, e.chooseFirmware),
  firmwareWriting: run(e.probe, e.chooseFirmware, e.lockBusy),
  looks: run(e.probe, e.chooseLooks),
  webcam: run(e.probe, e.chooseWebcam),
  oneMiss: run(e.probe, e.pingFails),
  gone: run(e.probe, e.pingFails, e.pingFails),
  webcamClosed: run(e.probe, e.chooseWebcam, { type: 'lock', why: 'closed' }),
} satisfies Record<string, ModeState>

/** Each state's mode, then the mode after each event in the order of EVENTS. */
const TABLE: Record<string, Mode[]> = {
  loading: [
    'loading',
    'chooser',
    'firmware',
    'looks',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
    'loading',
  ],
  chooser: [
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'firmware',
    'looks',
    'webcam',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
  ],
  firmware: [
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'looks',
    'webcam',
    'chooser',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
  ],
  firmwareWriting: [
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
    'firmware',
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
  looks: [
    'looks',
    'looks',
    'looks',
    'looks',
    'looks',
    'looks',
    'looks',
    'looks',
    'webcam',
    'chooser',
    'looks',
    'looks',
    'looks',
    'looks',
    'looks',
    'looks',
  ],
  webcam: [
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'looks',
    'webcam',
    'chooser',
    'chooser',
    'firmware',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
  ],
  oneMiss: [
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'firmware',
    'looks',
    'webcam',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'chooser',
    'gone',
  ],
  gone: [
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
    'gone',
  ],
  webcamClosed: [
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'chooser',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
    'webcam',
  ],
}

describe('the app mode: every state × every event', () => {
  for (const [name, state] of Object.entries(STATES))
    it(name, () => {
      const got = Object.values(EVENTS).map((event) => reduceMode(state, event).mode)
      const row = TABLE[name] ?? []
      expect([state.mode, got]).toEqual([row[0], row.slice(1)])
    })
  it('has a row for every state, and a cell for every event', () => {
    expect(Object.keys(TABLE).sort()).toEqual(Object.keys(STATES).sort())
    for (const row of Object.values(TABLE)) expect(row).toHaveLength(Object.keys(EVENTS).length + 1)
  })
})

describe("the chooser's webcam card depends only on the latest snapshot (review section 9, item 2)", () => {
  it('for every pair of snapshots', () => {
    const snaps = [
      { type: 'suggest', suggest: '' },
      { type: 'suggest', suggest: 'set-up' },
    ] as const
    for (const first of snaps)
      for (const last of snaps) expect(run(e.probe, first, last).suggest).toBe(run(e.probe, last).suggest)
  })
})
