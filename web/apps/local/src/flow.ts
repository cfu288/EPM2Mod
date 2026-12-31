// The installer's screens and every move between them, as one reducer: the page only renders the state and sends
// actions. Side effects (the server calls) stay in App.
import type { Card, Firmware, Job } from './api'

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

/** What an EPM2Mod install does about the film simulations: no look pack, the default ones, or the edited list. */
export type FilmChoice = 'keep' | 'default' | 'custom'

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
  /** The film editor is open instead of the film step's first page. */
  customizing: boolean
  /** The film simulations of the last job, for Try again. */
  films: FilmChoice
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
  | { type: 'customize'; on: boolean }
  | { type: 'make'; films: FilmChoice }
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
  customizing: false,
  films: 'keep',
  job: null,
  problem: null,
  finished: false,
}

/** Whether an EPM2Mod install is the camera's first: a camera that is connected and gives no version has Olympus's
 * firmware, or an EPM2Mod too early to hold film simulations. With no camera connected, the installer cannot know. */
export const firstInstall = (cameraLabel: string | null) => cameraLabel === ''

/** The first step is done: there is a card, or the user wants a zip. */
export const startReady = (state: State) => state.zip || state.card !== ''

/** The job is EPM2Mod for a broken image stabilizer: the tick stays when the user tries another firmware, but only
 * EPM2Mod uses it. */
export const noStabilizer = (state: State) => state.noStabilizer && state.firmware === 'epm2mod'

/** A build can start: no job is being started or written. The page calls the server only then, so a second press
 * does not start a second job. */
export const canMake = (state: State) => state.step !== 'build' || state.job?.done === true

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

export function reduce(state: State, action: Action): State {
  switch (action.type) {
    case 'zip':
      return { ...state, zip: action.zip }
    case 'card':
      return { ...state, card: action.card }
    case 'cards': {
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
    case 'go':
      if (!canGo(state, action.step)) return state
      return {
        ...state,
        step: action.step,
        reached: Math.max(state.reached, CHOICE_STEPS.indexOf(action.step)),
        problem: null,
      }
    case 'customize':
      return { ...state, customizing: action.on }
    case 'make':
      if (!canMake(state)) return state
      return { ...state, step: 'build', job: null, films: action.films, problem: null }
    case 'job': {
      const { job } = action
      const made = job?.done === true && job.error === null
      return { ...state, job, step: made && state.step === 'build' ? 'install' : state.step }
    }
    case 'resume':
      // the page opened while the server writes: show that job on Build, so the tools stay locked
      if (state.job !== null || action.job.done) return state
      return { ...state, step: 'build', firmware: action.job.firmware, job: action.job, problem: null }
    case 'refused':
      return { ...state, step: 'start', problem: action.problem }
    case 'problem':
      return { ...state, problem: action.problem }
    case 'restart':
      return { ...state, step: 'start', job: null, customizing: false, problem: null }
    case 'finished':
      return { ...state, finished: true }
  }
}
