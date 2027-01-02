// The firmware installer as a table: every state × every declared event has its expected step, so a new state or
// event cannot land without its row.
import { describe, expect, it } from 'vitest'
import { PRESET } from '@epm2mod/ui'
import type { Build, Card, HeldLook, Job } from './api'
import { canMake, initial, reduce, versionFor, type Action, type State, type StepId } from './flow'

const CARD: Card = {
  path: '/Volumes/CARD',
  name: 'CARD',
  size: 32e9,
  free: 31e9,
  label: 'CARD',
  camera: true,
  firmware: null,
  looks: null,
}
const OTHER: Card = { ...CARD, path: '/Volumes/OTHER' }

/** What the look pack on the card can be, and the list that the film step then starts from. */
const held = (...choices: string[]): HeldLook[] =>
  choices.map((choice) => ({
    film: choice,
    choice,
    record: choice.startsWith('own-') ? 'AAAA' : null,
    revision: 1,
    newest: 1,
  }))
const PACKS: Record<string, [HeldLook[] | null, boolean, readonly string[]]> = {
  none: [null, false, PRESET],
  'film simulations of the catalog': [held('velvia', 'olympus'), true, ['velvia', 'olympus']],
  'own LUTs': [held('own-1', 'velvia'), true, ['own-1', 'velvia']],
  'damaged or of a later format': [[], false, PRESET],
}

const job = (done: boolean, error: string | null = null) =>
  ({ job: 1, firmware: 'epm2mod', done, error, card: CARD.path, lines: [], step: 1, steps: 1 }) as unknown as Job

/** The events: the user's presses and the live facts (cards, the job, a reload). */
const EVENTS = {
  cardIn: { type: 'cards', cards: [CARD] },
  cardOut: { type: 'cards', cards: [] },
  otherCard: { type: 'cards', cards: [OTHER] },
  goStart: { type: 'go', step: 'start' },
  goFirmware: { type: 'go', step: 'firmware' },
  goFilms: { type: 'go', step: 'films' },
  make: { type: 'make', list: 'base' },
  jobRuns: { type: 'job', job: job(false) },
  jobOk: { type: 'job', job: job(true) },
  jobError: { type: 'job', job: job(true, 'The card is full.') },
  reload: { type: 'resume', job: job(false) },
  reloadDone: { type: 'resume', job: job(true) },
  reloadFailed: { type: 'resume', job: job(true, 'The card is full.') },
  refused: { type: 'refused', problem: 'The card is locked.' },
  restart: { type: 'restart' },
} satisfies Record<string, Action>

const e = EVENTS
const run = (...actions: Action[]) => actions.reduce(reduce, initial)
const PATHS = {
  start: [e.cardIn],
  firmware: [e.cardIn, e.goFirmware],
  films: [e.cardIn, e.goFirmware, e.goFilms],
  build: [e.cardIn, e.goFirmware, e.goFilms, e.make, e.jobRuns],
  buildFailed: [e.cardIn, e.goFirmware, e.goFilms, e.make, e.jobError],
  install: [e.cardIn, e.goFirmware, e.goFilms, e.make, e.jobOk],
} satisfies Record<string, Action[]>
const STATES = {
  films: run(...PATHS.films),
  start: run(...PATHS.start),
  build: run(...PATHS.build),
  buildFailed: run(...PATHS.buildFailed),
} satisfies Record<string, State>

/** Each state's step, then the step after each event in the order of EVENTS. */
const TABLE: Record<string, StepId[]> = {
  // prettier-ignore
  start: ['start', 'start', 'start', 'start', 'start', 'firmware', 'start', 'build', 'start', 'start', 'start', 'build', 'install', 'start', 'start', 'start'],
  // prettier-ignore
  firmware: ['firmware', 'firmware', 'firmware', 'firmware', 'start', 'firmware', 'films', 'build', 'firmware', 'firmware', 'firmware', 'build', 'install', 'firmware', 'start', 'start'],
  // prettier-ignore
  films: ['films', 'films', 'films', 'films', 'start', 'firmware', 'films', 'build', 'films', 'films', 'films', 'build', 'install', 'films', 'start', 'start'],
  // prettier-ignore
  build: ['build', 'build', 'build', 'build', 'build', 'build', 'build', 'build', 'build', 'install', 'build', 'build', 'build', 'build', 'start', 'start'],
  // prettier-ignore
  buildFailed: ['build', 'build', 'build', 'build', 'start', 'firmware', 'films', 'build', 'build', 'install', 'build', 'build', 'build', 'build', 'start', 'start'],
  // prettier-ignore
  install: ['install', 'install', 'install', 'install', 'install', 'install', 'install', 'build', 'install', 'install', 'install', 'install', 'install', 'install', 'start', 'start'],
}

describe('the installer: every state × every event', () => {
  it.each(Object.entries(PACKS))(
    'look pack on the card: %s, the same steps and its own list',
    (_, [looks, fromCard, choices]) => {
      const card = { ...CARD, looks }
      const withPack = (event: Action): Action => (event === e.cardIn ? { type: 'cards', cards: [card] } : event)
      for (const [name, path] of Object.entries(PATHS)) {
        const state = run(...path.map(withPack))
        const got = Object.values(EVENTS).map((event) => reduce(state, withPack(event)).step)
        expect([name, state.step, ...got]).toEqual([name, ...(TABLE[name] ?? [])])
      }
      const films = run(...PATHS.films.map(withPack))
      expect([films.base.fromCard, films.base.choices]).toEqual([fromCard, choices])
      // a pulled card keeps the list, stays the chosen one, and stops Build
      for (const event of [e.cardOut, e.otherCard]) {
        const pulled = reduce(films, event)
        expect([pulled.base, pulled.card, canMake(pulled)]).toEqual([films.base, CARD.path, false])
        expect(reduce(pulled, e.make)).toBe(pulled)
      }
      expect(canMake(run(...PATHS.films.map(withPack), e.cardOut, withPack(e.cardIn)))).toBe(true)
    },
  )
  it('the same card again keeps the open editor, and a card with another list closes it', () => {
    const editing = reduce(STATES.films, { type: 'customize', on: true })
    const again = [e.goFirmware, e.goFilms].reduce(reduce, editing)
    expect([again.customizing, again.base]).toEqual([true, editing.base])
    const changed: Action = { type: 'cards', cards: [{ ...CARD, looks: held('velvia') }] }
    expect([e.goStart, changed, e.goFilms].reduce(reduce, editing)).toMatchObject({ customizing: false })
  })
  it('a zip starts from the defaults', () => {
    const card: Action = { type: 'cards', cards: [{ ...CARD, looks: held('velvia') }] }
    expect(run(card, { type: 'zip', zip: true }, e.goFirmware, e.goFilms).base.fromCard).toBe(false)
  })
  it('Home clears the choices, and keeps the card', () => {
    const chosen = run(e.cardIn, { type: 'noStabilizer', on: true }, { type: 'firmware', firmware: 'films' }, e.restart)
    expect(chosen).toEqual({ ...initial, card: CARD.path, cards: [CARD] })
    // another object: the page then puts the list back
    expect(chosen.base).not.toBe(initial.base)
  })
  it('a reload brings back the job with its Disable IBIS, and a failed one starts again', () => {
    const back = run(e.cardIn, { type: 'resume', job: { ...job(false), no_stabilizer: true } })
    expect([back.step, back.noStabilizer]).toEqual(['build', true])
    expect(reduce(back, e.jobError)).toMatchObject({ step: 'start', job: null, problem: 'The card is full.' })
  })
  it('a look pack alone is for the camera, the card, or the installer, in this order', () => {
    const own = { label: '2027.01.05', level: 2 } as Build
    const card = { ...CARD, firmware: '2026.12.11' }
    expect(versionFor('2026.12.29', card, own)).toBe('2026.12.29')
    expect(versionFor('', card, own)).toBe('2026.11.30')
    expect(versionFor(null, card, own)).toBe('2026.12.11')
    expect(versionFor(null, { ...CARD, firmware: '2026.01.01' }, own)).toBe('2027.01.05')
    expect(versionFor(undefined, undefined, own)).toBe('2027.01.05')
  })
  it('has a row for every state, and a cell for every event', () => {
    expect(Object.keys(TABLE).sort()).toEqual(Object.keys(PATHS).sort())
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
