// The firmware installer as a table: every state × every declared event has its expected step, so a new state or
// event cannot land without its row.
import { describe, expect, it } from 'vitest'
import type { Card, Job } from './api'
import { canMake, initial, reduce, type Action, type State, type StepId } from './flow'

const CARD: Card = {
  path: '/Volumes/CARD',
  name: 'CARD',
  size: 32e9,
  free: 31e9,
  label: 'CARD',
  camera: true,
  firmware: null,
}
const job = (done: boolean, error: string | null = null) =>
  ({ job: 1, firmware: 'epm2mod', done, error, card: CARD.path, lines: [], step: 1, steps: 1 }) as unknown as Job

/** The events: the user's presses and the live facts (cards, the job, a reload). */
const EVENTS = {
  cardIn: { type: 'cards', cards: [CARD] },
  cardOut: { type: 'cards', cards: [] },
  goStart: { type: 'go', step: 'start' },
  goFirmware: { type: 'go', step: 'firmware' },
  goFilms: { type: 'go', step: 'films' },
  make: { type: 'make', films: 'default' },
  jobRuns: { type: 'job', job: job(false) },
  jobOk: { type: 'job', job: job(true) },
  jobError: { type: 'job', job: job(true, 'The card is full.') },
  reload: { type: 'resume', job: job(false) },
  refused: { type: 'refused', problem: 'The card is locked.' },
  restart: { type: 'restart' },
} satisfies Record<string, Action>

const e = EVENTS
const run = (...actions: Action[]) => actions.reduce(reduce, initial)
const STATES = {
  start: run(e.cardIn),
  firmware: run(e.cardIn, e.goFirmware),
  films: run(e.cardIn, e.goFirmware, e.goFilms),
  build: run(e.cardIn, e.goFirmware, e.goFilms, e.make, e.jobRuns),
  buildFailed: run(e.cardIn, e.goFirmware, e.goFilms, e.make, e.jobError),
  install: run(e.cardIn, e.goFirmware, e.goFilms, e.make, e.jobOk),
} satisfies Record<string, State>

/** Each state's step, then the step after each event in the order of EVENTS. */
const TABLE: Record<string, StepId[]> = {
  // prettier-ignore
  start: ['start', 'start', 'start', 'start', 'firmware', 'start', 'build', 'start', 'start', 'start', 'build', 'start', 'start'],
  // prettier-ignore
  firmware: ['firmware', 'firmware', 'firmware', 'start', 'firmware', 'films', 'build', 'firmware', 'firmware', 'firmware', 'build', 'start', 'start'],
  // prettier-ignore
  films: ['films', 'films', 'films', 'start', 'firmware', 'films', 'build', 'films', 'films', 'films', 'build', 'start', 'start'],
  // prettier-ignore
  build: ['build', 'build', 'build', 'build', 'build', 'build', 'build', 'build', 'install', 'build', 'build', 'start', 'start'],
  // prettier-ignore
  buildFailed: ['build', 'build', 'build', 'start', 'firmware', 'films', 'build', 'build', 'install', 'build', 'build', 'start', 'start'],
  // prettier-ignore
  install: ['install', 'install', 'install', 'install', 'install', 'install', 'build', 'install', 'install', 'install', 'install', 'start', 'start'],
}

describe('the installer: every state × every event', () => {
  for (const [name, state] of Object.entries(STATES))
    it(name, () => {
      const got = Object.values(EVENTS).map((event) => reduce(state, event).step)
      const row = TABLE[name] ?? []
      expect([state.step, got]).toEqual([row[0], row.slice(1)])
    })
  it('has a row for every state, and a cell for every event', () => {
    expect(Object.keys(TABLE).sort()).toEqual(Object.keys(STATES).sort())
    for (const row of Object.values(TABLE)) expect(row).toHaveLength(Object.keys(EVENTS).length + 1)
  })
  it('a second press of Build does not start a second job, and Try again after a failure does', () => {
    const pending = reduce(STATES.films, e.make)
    expect(canMake(pending)).toBe(false)
    expect(reduce(pending, e.make)).toBe(pending)
    expect(canMake(STATES.build)).toBe(false)
    expect(canMake(STATES.buildFailed)).toBe(true)
  })
  it('keeps the cards plugged in now', () => {
    expect(STATES.start.cards).toEqual([CARD])
    expect(reduce(STATES.start, e.cardOut).cards).toEqual([])
  })
})
