// Which firmware a look pack is for, as a table: every state × every event of the design note's section 4
// (experiments/2026-12-31-look-versions/NOTES.md). cli/tests/component/test_lookfile.py has the levels of the same labels.
import { act, renderHook } from '@testing-library/react'
import { filmOfLook } from './customLooks'
import { recordFor, registerFilm, type Film } from './films'
import {
  chosenFirmware,
  firmwareOf,
  initialVersion,
  reduceVersion,
  released,
  versions,
  type VersionAction,
} from './firmware'
import { olympusSlots } from './selection'
import { useLooks } from './useLooks'

const OWN = { label: '2027.02.01', level: 2 }
const CAMERA = '2027.01.15'
const OLDEST = '2026.11.30'
const CARD = '2026.12.11'

const EVENTS = {
  plugIn: { type: 'camera', label: CAMERA },
  plugInOther: { type: 'camera', label: '2026.12.29' },
  plugInNoVersion: { type: 'camera', label: '' },
  unplug: { type: 'camera', label: null },
  choose: { type: 'choose', label: '2026.12.11' },
  flashed: { type: 'flashed' },
} satisfies Record<string, VersionAction>

const e = EVENTS
const run = (...actions: VersionAction[]) => actions.reduce(reduceVersion, initialVersion)
const STATES = {
  nothing: initialVersion,
  read: run(e.plugIn),
  readThenUnplugged: run(e.plugIn, e.unplug),
  chosen: run(e.choose),
  readThenChosen: run(e.plugIn, e.choose),
  noVersion: run(e.plugInNoVersion),
  flashedWhileConnected: run(e.plugIn, e.flashed),
}

/** For each state, the version in use, then the one after each event in the order of EVENTS; `card` is the update file's, `-` none. */
const TABLE: Record<keyof typeof STATES, string[]> = {
  nothing: ['-', CAMERA, '2026.12.29', OLDEST, '-', '2026.12.11', '-'],
  read: [CAMERA, CAMERA, '2026.12.29', OLDEST, CAMERA, '2026.12.11', '-'],
  readThenUnplugged: [CAMERA, CAMERA, '2026.12.29', OLDEST, CAMERA, '2026.12.11', '-'],
  chosen: ['2026.12.11', CAMERA, '2026.12.29', '2026.12.11', '2026.12.11', '2026.12.11', '-'],
  // the same camera, still connected, does not undo the choice
  readThenChosen: ['2026.12.11', '2026.12.11', '2026.12.29', '2026.12.11', '2026.12.11', '2026.12.11', '-'],
  noVersion: [OLDEST, CAMERA, '2026.12.29', OLDEST, OLDEST, '2026.12.11', '-'],
  // the old version is not read again until the camera was away
  flashedWhileConnected: ['-', '-', '2026.12.29', OLDEST, '-', '2026.12.11', '-'],
}

describe('the version of the camera: every state × every event', () => {
  for (const [name, state] of Object.entries(STATES))
    it(name, () => {
      const got = [state, ...Object.values(EVENTS).map((event) => reduceVersion(state, event))]
      expect(got.map((s) => s.label ?? '-')).toEqual(TABLE[name as keyof typeof STATES])
      // with no version read or chosen, the card's update file says it, and without one the newest
      for (const s of got) {
        expect(chosenFirmware(s, CARD, OWN).label).toBe(s.label ?? CARD)
        expect(chosenFirmware(s, null, OWN).label).toBe(s.label ?? OWN.label)
      }
    })

  it('a camera read again after the update has its new version', () => {
    expect(run(e.plugIn, e.flashed, e.unplug, e.plugInOther).label).toBe('2026.12.29')
  })
})

describe('what a version reads', () => {
  it.each([
    ['2026.11.29', 0], // older than every final release
    ['2026.11.30', 1],
    ['2026.12.05', 1], // a test build between two releases
    ['2027.02.01', 2], // the installer's own build
    ['2027.05.01', 2], // newer than the installer
  ])('%s: level %i', (label, level) => {
    expect(firmwareOf(label, OWN)).toEqual({ label, level })
  })

  it('the versions to select: the newest first, and one that is in use and not a release', () => {
    expect(versions()).toEqual(released.map((f) => f.label).reverse())
    expect(versions(OWN, '2026.12.05').slice(0, 4)).toEqual(['2027.02.01', '2026.12.29', '2026.12.11', '2026.12.05'])
  })
})

/** A look record with a revision (byte 162), which uses Natural's color table (byte 161) or not. */
const record = (table: boolean, revision: number) => {
  const bytes = new Uint8Array(1708)
  bytes[161] = table ? 1 : 0
  bytes[162] = revision
  return bytes
}
const base64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes))
const film = (id: string, ...records: Uint8Array[]): Film => ({
  id,
  name: id,
  film: id,
  kind: '',
  medium: '',
  note: '',
  license: '',
  records: records.map(base64),
})

describe('the revision that a firmware gets', () => {
  const both = film('both', record(false, 1), record(true, 2))
  const only = film('only', record(true, 1))

  it('is the newest one that it reads', () => {
    expect(recordFor(both, 1)?.[162]).toBe(1)
    expect(recordFor(both, 2)?.[162]).toBe(2)
    expect(recordFor(only, 1)).toBeUndefined()
  })

  it('a saved LUT works with every version: with the table, or its fit without it', () => {
    const look = {
      id: 'x',
      name: 'x',
      record: record(true, 0),
      base: record(false, 0),
      summary: { grade: 'close' as const, groups: [] },
      source: 'x.cube',
      date: '',
    }
    expect(recordFor(filmOfLook(look), 1)?.[161]).toBe(0)
    expect(recordFor(filmOfLook(look), 2)?.[161]).toBe(1)
  })

  it('a film simulation that the version cannot use leaves its row, and comes back with the first version', () => {
    registerFilm(only)
    const rows = () => olympusSlots().map((row, i) => (i === 2 ? { key: 'only', filmId: 'only' } : row))
    const custom = [only]
    const { result, rerender } = renderHook(({ level }) => useLooks(rows, custom, level), {
      initialProps: { level: 2 },
    })
    expect(result.current.items[2]?.filmId).toBe('only')
    rerender({ level: 1 })
    expect(result.current.items[2]?.filmId).toBeNull()
    expect(result.current.hidden).toEqual([{ art: 3, film: only }])
    expect(result.current.unused).not.toContain(only)
    act(() => {
      result.current.move(2, 0)
    })
    rerender({ level: 2 })
    expect(result.current.items[0]?.filmId).toBe('only')
    expect(result.current.hidden).toEqual([])
  })
})
