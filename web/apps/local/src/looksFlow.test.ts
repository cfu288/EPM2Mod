// The Film simulations tool as a table (state-machine review, section 8): every state × every declared event has its
// expected step, so a new state or event cannot land without its row.
import { describe, expect, it } from 'vitest'
import type { Card, Job } from './api'
import {
  canStartWrite,
  canWrite,
  firmwareLine,
  initialLooks,
  reduceLooks,
  type LooksAction,
  type LooksState,
  type LooksStep,
} from './looksFlow'

const CARD: Card = {
  path: '/Volumes/CARD',
  name: 'CARD',
  size: 32e9,
  free: 31e9,
  label: 'CARD',
  camera: false,
  firmware: null,
}
const job = (done: boolean, error: string | null = null) =>
  ({ job: 1, firmware: 'films', done, error, card: CARD.path, lines: [], step: 1, steps: 1 }) as unknown as Job

/** The events: the user's presses and the live facts (cards, the job). */
const EVENTS = {
  next: { type: 'next' },
  back: { type: 'back' },
  cardIn: { type: 'cards', cards: [CARD] },
  cardOut: { type: 'cards', cards: [] },
  write: { type: 'write' },
  refused: { type: 'refused', problem: 'The card is locked: slide its switch up.' },
  jobRuns: { type: 'job', job: job(false) },
  jobOk: { type: 'job', job: job(true) },
  jobError: { type: 'job', job: job(true, 'The card is full: 2 MB free, 3 MB needed.') },
  jobFails: { type: 'job', job: job(false, 'The card was taken out.') },
  reload: { type: 'resume', job: job(false) },
  zipFails: { type: 'problem', problem: 'The zip could not be saved.' },
  home: { type: 'home' },
} satisfies Record<string, LooksAction>

const run = (...actions: LooksAction[]) => actions.reduce(reduceLooks, initialLooks)
const STATES = {
  choose: run(EVENTS.cardIn),
  where: run(EVENTS.cardIn, EVENTS.next),
  whereNoCard: run(EVENTS.next),
  writing: run(EVENTS.cardIn, EVENTS.next, EVENTS.write),
  writingFailed: run(EVENTS.cardIn, EVENTS.next, EVENTS.write, EVENTS.jobFails),
  load: run(EVENTS.cardIn, EVENTS.next, EVENTS.write, EVENTS.jobOk),
} satisfies Record<string, LooksState>

/** Each state's step, then the step after each event in the order of EVENTS. */
const TABLE: Record<string, LooksStep[]> = {
  choose: [
    'choose',
    'where',
    'choose',
    'choose',
    'choose',
    'choose',
    'choose',
    'choose',
    'choose',
    'choose',
    'choose',
    'writing',
    'choose',
    'choose',
  ],
  where: [
    'where',
    'where',
    'choose',
    'where',
    'where',
    'writing',
    'where',
    'where',
    'where',
    'where',
    'where',
    'writing',
    'where',
    'choose',
  ],
  whereNoCard: [
    'where',
    'where',
    'choose',
    'where',
    'where',
    'where',
    'where',
    'where',
    'where',
    'where',
    'where',
    'writing',
    'where',
    'choose',
  ],
  writing: [
    'writing',
    'writing',
    'writing',
    'writing',
    'writing',
    'writing',
    'where',
    'writing',
    'load',
    'where',
    'writing',
    'writing',
    'writing',
    'choose',
  ],
  writingFailed: [
    'writing',
    'writing',
    'where',
    'writing',
    'writing',
    'writing',
    'where',
    'writing',
    'load',
    'where',
    'writing',
    'writing',
    'writing',
    'choose',
  ],
  load: [
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'load',
    'choose',
  ],
}

describe('the Film simulations tool: every state × every event', () => {
  for (const [name, state] of Object.entries(STATES))
    it(name, () => {
      const got = Object.values(EVENTS).map((event) => reduceLooks(state, event).step)
      const row = TABLE[name] ?? []
      expect([state.step, got]).toEqual([row[0], row.slice(1)])
    })
  it('has a row for every state, and a cell for every event', () => {
    expect(Object.keys(TABLE).sort()).toEqual(Object.keys(STATES).sort())
    for (const row of Object.values(TABLE)) expect(row).toHaveLength(Object.keys(EVENTS).length + 1)
  })
})

describe('the Film simulations tool', () => {
  it('writes only to a card that is plugged in, and chooses it when it is the only one', () => {
    expect(canWrite(STATES.where)).toBe(true)
    expect(canWrite(reduceLooks(STATES.where, EVENTS.cardOut))).toBe(false)
    expect(canWrite(reduceLooks(STATES.whereNoCard, { type: 'zip', zip: true }))).toBe(true)
  })

  it("shows the server's refusal and the job's error on the card step, to try again (card full, card locked)", () => {
    expect(reduceLooks(STATES.writing, EVENTS.jobError).problem).toMatch(/card is full/)
    expect(reduceLooks(STATES.writing, EVENTS.refused).problem).toMatch(/locked/)
  })

  it('says what the camera can load (L3)', () => {
    expect(firmwareLine(null, 0)).toEqual({
      line: expect.stringMatching(/Install EPM2Mod firmware/) as string,
      install: false,
    })
    expect(firmwareLine('', 0)).toMatchObject({ install: true })
    expect(firmwareLine('2027.02.15', 1).line).toBe('The connected camera runs EPM2Mod 2027.02.15 and can load these.')
    expect(firmwareLine('2026.11.18', 0)).toMatchObject({ install: true })
  })

  it('Back after a failed write returns to the card step, and Try again writes again (A1)', () => {
    const back = reduceLooks(STATES.writingFailed, EVENTS.back)
    expect([back.step, back.job]).toEqual(['where', null])
    expect(reduceLooks(STATES.writingFailed, EVENTS.write)).toMatchObject({ step: 'writing', job: null })
  })

  it('a second press of Write does not start a second job', () => {
    expect(canStartWrite(STATES.where)).toBe(true)
    expect(canStartWrite(STATES.writing)).toBe(false)
  })

  it('a reload does not reopen a finished job or a firmware job', () => {
    expect(reduceLooks(initialLooks, { type: 'resume', job: job(true) }).step).toBe('choose')
    expect(reduceLooks(initialLooks, { type: 'resume', job: { ...job(false), firmware: 'epm2mod' } }).step).toBe(
      'choose',
    )
  })
})
