// The Film simulations tool's state, as one reducer (state-machine review, section 8): choose the 12 ART entries,
// choose the card or a zip, write the look pack, then load it on the camera. The firmware installer is unchanged; this
// tool writes only EPM2LOOK.BIN (`POST /api/make` with firmware `films`). The camera's firmware is a live fact shown
// on the first screen, not a step.
import type { Card, Job } from './api'

export type LooksStep = 'choose' | 'where' | 'writing' | 'load'

export interface LooksState {
  step: LooksStep
  zip: boolean
  /** The chosen card's path, '' for none. */
  card: string
  /** The cards plugged in now. */
  cards: Card[]
  job: Job | null
  problem: string | null
}

export type LooksAction =
  | { type: 'next' }
  | { type: 'back' }
  | { type: 'zip'; zip: boolean }
  | { type: 'card'; card: string }
  | { type: 'cards'; cards: Card[] }
  | { type: 'write' }
  | { type: 'refused'; problem: string }
  | { type: 'problem'; problem: string }
  | { type: 'job'; job: Job | null }
  | { type: 'resume'; job: Job }
  | { type: 'home' }

export const initialLooks: LooksState = { step: 'choose', zip: false, card: '', cards: [], job: null, problem: null }

/** The steps as the timeline names them. */
export const LOOKS_STEPS: { id: LooksStep; label: string }[] = [
  { id: 'choose', label: 'Choose' },
  { id: 'where', label: 'Card' },
  { id: 'writing', label: 'Write' },
  { id: 'load', label: 'Load' },
]

/** Write can start: a zip, or a card that is plugged in. */
export const canWrite = (s: LooksState) => s.zip || s.cards.some((c) => c.path === s.card)

/** The job on the Write step failed: Back and Try again are offered. */
const failed = (s: LooksState) => s.step === 'writing' && s.job?.error != null

/** Write can start now: from the card step, or again after a failed job. The page calls the server only then, so a
 * second press does not start a second job. */
export const canStartWrite = (s: LooksState) => (s.step === 'where' || failed(s)) && canWrite(s)

/** A job is writing: the tools stay locked. */
export const writing = (s: LooksState) => s.step === 'writing' && s.job?.done !== true

/** What the camera's firmware means for Load Looks (`GET /api/tether`'s `label`): `null` no camera on USB or not
 * read yet, '' no EPM2Mod build label, else the build, with what it reads (`level`, packages/ui lib/firmware.ts). */
export function firmwareLine(label: string | null | undefined, level: number): { line: string; install: boolean } {
  if (label === null || label === undefined)
    return {
      line: 'Load Looks is part of EPM2Mod. Install EPM2Mod firmware on your camera to load these.',
      install: false,
    }
  if (label === '')
    return {
      line: "The connected camera does not give its version: it has Olympus's firmware or an older EPM2Mod. If MENU → SETUP → Custom Menu → J. Utility has no Load Looks row, install EPM2Mod first.",
      install: true,
    }
  if (level === 0)
    return {
      line: `The connected camera runs EPM2Mod ${label}, which is too old for these film simulations. Update EPM2Mod first.`,
      install: true,
    }
  return { line: `The connected camera runs EPM2Mod ${label} and can load these.`, install: false }
}

export function reduceLooks(state: LooksState, action: LooksAction): LooksState {
  switch (action.type) {
    case 'next':
      return state.step === 'choose' ? { ...state, step: 'where', problem: null } : state
    case 'back':
      if (failed(state)) return { ...state, step: 'where', job: null }
      return state.step === 'where' ? { ...state, step: 'choose', problem: null } : state
    case 'zip':
      return { ...state, zip: action.zip }
    case 'card':
      return { ...state, card: action.card }
    case 'cards': {
      // the list follows the cards plugged in; a card is chosen for the user only when it is the only one
      const { cards } = action
      const card = cards.some((c) => c.path === state.card)
        ? state.card
        : cards.length === 1
          ? (cards[0]?.path ?? '')
          : ''
      return { ...state, cards, card }
    }
    case 'write':
      return canStartWrite(state) ? { ...state, step: 'writing', job: null, problem: null } : state
    case 'refused':
      return state.step === 'writing' ? { ...state, step: 'where', problem: action.problem } : state
    case 'problem':
      return { ...state, problem: action.problem }
    case 'job': {
      const { job } = action
      if (state.step !== 'writing') return state
      if (job?.done && job.error !== null) return { ...state, step: 'where', job: null, problem: job.error }
      return { ...state, job, step: job?.done ? 'load' : 'writing' }
    }
    case 'resume':
      // a page opened (or reloaded) while the server writes a look pack shows that job
      if (state.job !== null || action.job.firmware !== 'films' || action.job.done) return state
      return { ...state, job: action.job, step: 'writing' }
    case 'home':
      return { ...initialLooks, cards: state.cards, zip: state.zip, card: state.card }
  }
}
