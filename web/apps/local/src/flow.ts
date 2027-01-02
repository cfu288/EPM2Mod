// The installer's screens and every move between them, as one reducer: the page only renders the state and sends
// actions. Side effects (the server calls) stay in App.
import { PRESET, released } from '@epm2mod/ui'
import type { Build, Card, Firmware, HeldLook, Job } from './api'

export type StepId = 'start' | 'firmware' | 'films' | 'build' | 'install'

/** The steps of each choice of firmware: Olympus's own has no film looks. */
export const FLOWS: Record<Firmware, StepId[]> = {
  epm2mod: ['start', 'firmware', 'films', 'build', 'install'],
  original: ['start', 'firmware', 'build', 'install'],
  films: ['start', 'firmware', 'films', 'build', 'install'],
}

const LABELS: Record<StepId, string> = {
  start: 'Start',
  firmware: 'Firmware',
  films: 'Film simulations',
  build: 'Build',
  install: 'Install',
}
/** The film file alone is written and loaded, not built and installed. */
const FILM_LABELS: Partial<Record<StepId, string>> = { build: 'Write', install: 'Load' }

export const labels = (firmware: Firmware) =>
  FLOWS[firmware].map((id) => (firmware === 'films' ? FILM_LABELS[id] : undefined) ?? LABELS[id])

/** The steps the user chooses on, in order; the build and install steps come only from a job. */
const CHOICE_STEPS: StepId[] = ['start', 'firmware', 'films']

export interface Base {
  fromCard: boolean
  /** What each of the 12 ART entries gets: a film id, `own-…`, or `olympus`. */
  choices: readonly string[]
  /** The entries that are the user's own LUTs. */
  own: readonly HeldLook[]
  /** For each entry, its version on the card and the newer one, like `v1 → v2`; '' when there is no newer one. */
  updates: readonly string[]
}

/** The film simulations of a job: the ones of the film step's first page, the edited ones, or none (Skip). */
export type List = 'base' | 'custom' | 'none'

export interface State {
  step: StepId
  /** The furthest of CHOICE_STEPS reached: the timeline goes back and forward to any step up to it. */
  reached: number
  firmware: Firmware
  /** EPM2Mod for a camera whose image stabilizer is broken (the Firmware step's Other options). */
  noStabilizer: boolean
  zip: boolean
  /** The chosen card's path, '' for none. */
  card: string
  /** The cards plugged in now. */
  cards: Card[]
  /** The list that the film step starts from: the look pack on the card, or the defaults. */
  base: Base
  /** The film editor is open instead of the film step's first page. */
  customizing: boolean
  /** The list that the editor started from: `base`, or the defaults for a new one. */
  editing: 'base' | 'default'
  /** The film simulations of the last job, for Try again. */
  last: List
  job: Job | null
  problem: string | null
  finished: boolean
}

export type Action =
  | { type: 'zip'; zip: boolean }
  | { type: 'card'; card: string }
  | { type: 'cards'; cards: Card[] }
  | { type: 'firmware'; firmware: Firmware }
  | { type: 'noStabilizer'; on: boolean }
  | { type: 'go'; step: StepId }
  | { type: 'customize'; on: boolean; editing?: State['editing'] }
  | { type: 'make'; list: List }
  | { type: 'job'; job: Job | null }
  | { type: 'resume'; job: Job }
  | { type: 'refused'; problem: string }
  | { type: 'problem'; problem: string | null }
  | { type: 'restart' }
  | { type: 'finished' }

export const initial: State = {
  step: 'start',
  reached: 0,
  firmware: 'epm2mod',
  noStabilizer: false,
  zip: false,
  card: '',
  cards: [],
  base: { fromCard: false, choices: PRESET, own: [], updates: [] },
  customizing: false,
  editing: 'base',
  last: 'base',
  job: null,
  problem: null,
  finished: false,
}

/** The first step is done: there is a card, or the user wants a zip. */
export const startReady = (state: State) => state.zip || state.card !== ''

/** The files have a place to go: a zip, or the chosen card is plugged in. */
export const canWrite = (state: State) => state.zip || state.cards.some((c) => c.path === state.card)

/** The job is EPM2Mod for a broken image stabilizer: the tick stays when the user tries another firmware, but only
 * EPM2Mod uses it. */
export const noStabilizer = (state: State) => state.noStabilizer && state.firmware === 'epm2mod'

/** A build can start: the card is in, and no job is being started or written. The page calls the server only then, so a second press
 * does not start a second job. */
export const canMake = (state: State) => canWrite(state) && (state.step !== 'build' || state.job?.done === true)

/** Whether the user can go to a step now (Next, Back, or the timeline). */
export function canGo(state: State, step: StepId): boolean {
  const target = CHOICE_STEPS.indexOf(step)
  if (target < 0 || step === state.step || !FLOWS[state.firmware].includes(step)) return false
  // while a job runs, or after it made the files, the way back is Home; a failed job can go back
  if (state.step === 'build' && state.job?.error == null) return false
  if (state.step === 'install') return false
  const flow = FLOWS[state.firmware]
  if (target > state.reached && flow[flow.indexOf(state.step) + 1] !== step) return false
  return target === 0 || startReady(state)
}

/** Whether the timeline offers a step: one the user can go to and has been on before. */
export const onTimeline = (state: State, step: StepId) =>
  canGo(state, step) && CHOICE_STEPS.indexOf(step) <= state.reached

/** The list for the film step: the card's look pack, else the defaults. A pulled card changes nothing. */
function baseOf(state: State): Base {
  const looks = state.zip ? null : state.cards.find((c) => c.path === state.card)?.looks
  if (looks === undefined) return state.base
  const base = looks?.length
    ? {
        fromCard: true,
        choices: looks.map((look) => look.choice),
        own: looks.filter((look) => look.record !== null),
        updates: looks.map(({ revision, newest }) =>
          newest > revision ? `v${String(revision)} → v${String(newest)}` : '',
        ),
      }
    : initial.base
  // the same list again keeps the user's changes
  return JSON.stringify(base) === JSON.stringify(state.base) ? state.base : base
}

/** The version that a look pack alone is for: the connected camera's, else the one of the card's update file, else the
 * installer's own. A camera that gives no version ('') has one of the first releases, or Olympus's firmware. */
export function versionFor(label: string | null | undefined, card: Card | undefined, own: Build): string {
  const oldest = released[0]?.label ?? ''
  if (label != null) return label || oldest
  return card?.firmware && card.firmware >= oldest ? card.firmware : own.label
}

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case 'zip':
      return { ...state, zip: action.zip }
    case 'card':
      return { ...state, card: action.card }
    case 'cards': {
      // after the first screen a pulled card stays the chosen one
      if (state.step !== 'start') return { ...state, cards: action.cards }
      // a card is chosen for the user only when it is the only one, or the only camera card
      const { cards } = action
      const camera = cards.filter((c) => c.camera)
      const card = cards.some((c) => c.path === state.card)
        ? state.card
        : cards.length === 1
          ? (cards[0]?.path ?? '')
          : camera.length === 1
            ? (camera[0]?.path ?? '')
            : ''
      return { ...state, cards, card }
    }
    case 'firmware':
      return { ...state, firmware: action.firmware }
    case 'noStabilizer':
      return { ...state, noStabilizer: action.on }
    case 'go': {
      if (!canGo(state, action.step)) return state
      const base = action.step === 'films' ? baseOf(state) : state.base
      return {
        ...state,
        base,
        customizing: state.customizing && base === state.base,
        editing: base === state.base ? state.editing : 'base',
        step: action.step,
        reached: Math.max(state.reached, CHOICE_STEPS.indexOf(action.step)),
        problem: null,
      }
    }
    case 'customize':
      return { ...state, customizing: action.on, editing: action.editing ?? state.editing }
    case 'make':
      if (!canMake(state)) return state
      return { ...state, step: 'build', job: null, last: action.list, problem: null }
    case 'job': {
      const { job } = action
      const made = job?.done === true && job.error === null
      // after a reload the list of a failed job is not known: start again
      if (state.step === 'build' && state.reached === 0 && job?.error != null)
        return { ...state, step: 'start', job: null, problem: job.error }
      return { ...state, job, step: made && state.step === 'build' ? 'install' : state.step }
    }
    case 'resume':
      // the page opened while the server writes, or on the steps of a finished job: show that job
      if (state.job !== null || action.job.error !== null) return state
      return {
        ...state,
        step: action.job.done ? 'install' : 'build',
        reached: 0,
        firmware: action.job.firmware,
        noStabilizer: action.job.no_stabilizer,
        zip: action.job.card === null,
        job: action.job,
        problem: null,
      }
    case 'refused':
      return { ...state, step: 'start', problem: action.problem }
    case 'problem':
      return { ...state, problem: action.problem }
    case 'restart':
      // the next camera gets nothing of this one
      return { ...initial, base: { ...initial.base }, zip: state.zip, card: state.card, cards: state.cards }
    case 'finished':
      return { ...state, finished: true }
  }
}
