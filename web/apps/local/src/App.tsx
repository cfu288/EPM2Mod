import { lazy, Suspense, useCallback, useEffect, useId, useReducer, useRef, useState, type ReactNode } from 'react'
import { ArrowDownTrayIcon, ArrowPathIcon, ChevronRightIcon } from '@heroicons/react/20/solid'
import {
  chosenFirmware,
  choicesOf,
  filmById,
  FilmCredit,
  FIND_MENU,
  FIRMWARE_PATH,
  FirmwareSelect,
  FLASH_CREDIT,
  HiddenFilms,
  MenuEditor,
  PageFrame,
  PRESET,
  presetSlots,
  REPO,
  save,
  slots,
  StripPreview,
  useLooks,
  initialVersion,
  reduceVersion,
  runsEpm2mod,
  type Firmware,
  type Looks,
  type Version,
  type VersionAction,
} from '@epm2mod/ui'
import {
  api,
  type ArtSlot,
  type Build,
  type Card,
  type DeviceServer,
  type Firmware as Install,
  type Job,
  type WebcamServer,
} from './api'
import {
  canStartWrite,
  canWrite,
  firmwareLine,
  initialLooks,
  LOOKS_STEPS,
  reduceLooks,
  writing as looksWriting,
} from './looksFlow'
import type { LooksAction, LooksState } from './looksFlow'
import {
  canMake,
  FLOWS,
  initial,
  labels,
  noStabilizer,
  onTimeline,
  reduce,
  startReady,
  type FilmChoice,
  type Action,
  type State,
} from './flow'
import { AppMenu } from './AppMenu'
import {
  canLeave,
  canGoHome,
  hasMenu,
  pinging,
  initialMode,
  reduceMode,
  tools,
  TOOL_TITLES,
  type ModeState,
  type Suggest,
  type Tool,
} from './mode'
import { Choice, primary, secondary, Step } from './parts'
import { TetherPage } from './Tether'
import { Timeline } from './Timeline'
import { installed, removalProblem, webcamCardState } from './setupFlow'
import { running as tetherRunning } from './tetherFlow'
import { HELP as WEBCAM_HELP, WebcamSetup } from './WebcamSetup'

const ZIP_NAME = 'EPM2Mod-card.zip'
// loaded on the Install step: the camera drawings are most of the page's weight
const FlashSteps = lazy(() => import('@epm2mod/ui/FlashSteps').then((module) => ({ default: module.FlashSteps })))
const FlashDrawing = lazy(() => import('@epm2mod/ui/FlashDrawing').then((module) => ({ default: module.FlashDrawing })))
/** The button that writes a look pack: to the card, or into a zip. */
const writeLabel = (zip: boolean) => (zip ? 'Create zip' : 'Write to SD card')

const HELP = `${REPO}/blob/main/docs/user/install.md`

/** The guide that the menu's Help opens, for each tool. */
const TOOL_HELP: Record<Tool, string> = {
  firmware: HELP,
  webcam: WEBCAM_HELP,
  looks: `${REPO}/blob/main/docs/guide/film-looks.md`,
  tether: `${REPO}/blob/main/docs/guide/tethered-shooting.md`,
}

function useInterval(fn: () => Promise<void>, ms: number | null) {
  useEffect(() => {
    if (ms == null) return
    let pending = false
    const timer = window.setInterval(() => {
      if (pending) return
      pending = true
      void fn().finally(() => {
        pending = false
      })
    }, ms)
    return () => {
      window.clearInterval(timer)
    }
  }, [fn, ms])
}

/** A card in the list: its name and size, the folder too when another card has the same; a camera's card says so. */
const cardLabel = (c: Card, cards: Card[]) => {
  const short = (d: Card) => `${d.name || 'SD card'} · ${String(Math.round(d.size / 1e9))} GB`
  const twin = cards.some((d) => d.path !== c.path && short(d) === short(c))
  return `${c.camera ? 'Camera card: ' : ''}${short(c)}${twin ? ` · ${c.path}` : ''}`
}
const NO_CUSTOM: never[] = []
/** The version in the selected card's update file. */
const cardOf = (state: { cards: Card[]; card: string }) =>
  state.cards.find((c) => c.path === state.card)?.firmware ?? null
const DEFAULT_CHOICES = choicesOf(presetSlots())

/** What the user sees while the job runs, and the step of the job (`steps` of `epm2mod serve`) that ends each one. */
function stages(job: Job | null, firmware: Install) {
  const write = job?.card == null ? 'Prepare the zip' : 'Write to the SD card'
  if (firmware === 'films') return [{ label: write, step: 1 }]
  if (firmware === 'original')
    return [
      { label: 'Download and verify original Olympus firmware', step: 1 },
      { label: write, step: 2 },
    ]
  return [
    { label: 'Download original Olympus firmware', step: 1 },
    { label: 'Add EPM2Mod', step: 3 },
    { label: 'Check the result', step: 4 },
    { label: write, step: 5 },
  ]
}

/** The camera steps that the flash steps (FlashSteps) show, one at a time with drawings. */
const FLASH_IDS = new Set(['insert', 'flash', 'wait', 'restart'])

/** The camera steps as the list shows them: the flash steps of a firmware install become one item, the slides. */
function listed(steps: Job['camera_steps']): ({ id: string; text: string } | 'flash')[] {
  if (!steps.some((step) => step.id === 'flash')) return steps
  const first = steps.findIndex((step) => FLASH_IDS.has(step.id))
  return [...steps.slice(0, first), 'flash', ...steps.slice(first).filter((step) => !FLASH_IDS.has(step.id))]
}

const message = (error: unknown) => (error instanceof Error ? error.message : String(error))

function BackButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={`${secondary} sm:mr-auto`}>
      Back
    </button>
  )
}

/** What each of the 12 ART entries holds, in two columns: a film simulation by the name the camera shows, or its Olympus art filter. */
function ArtMenu({ title, slots }: { title: string; slots: ArtSlot[] }) {
  const id = useId()
  return (
    <section aria-labelledby={id}>
      <h2 id={id} className="font-bold">
        {title}
      </h2>
      <ol className="mt-2 grid gap-x-8 gap-y-1 text-sm sm:grid-flow-col sm:grid-cols-2 sm:grid-rows-6">
        {slots.map((slot) => (
          <li key={slot.art} className="flex gap-x-3">
            <span className="w-14 shrink-0 font-bold">ART {slot.art}</span>
            {slot.film ?? (
              <span>
                {slot.entry} <span className="text-muted">· Olympus art filter</span>
              </span>
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}

/** The default film simulations as the ART menu will show them. */
const DEFAULT_MENU: ArtSlot[] = PRESET.map((id, index) => ({
  art: index + 1,
  entry: slots[index]?.entry ?? '',
  film: filmById(id).name,
}))

const REPLACES =
  'This list does not show what is in your camera now. It replaces all 12 entries of the ART menu, so write down your own film simulations first if you want to choose them again.'

/** The camera's firmware that a look pack is made for: read, or for the user to select. */
function CameraFirmware({
  version,
  card,
  build,
  dispatch,
}: {
  version: Version
  /** The version in the selected card's update file. */
  card: string | null
  build: Build
  dispatch: (action: VersionAction) => void
}) {
  const { label, from } = chosenFirmware(version, card, build)
  const path = `On the camera, go to ${FIRMWARE_PATH}`
  const select = `${path} and select the version that it shows. If the list does not have it, select the closest older one.`
  return (
    <FirmwareSelect
      label={label}
      own={build}
      onChoose={(chosen) => {
        dispatch({ type: 'choose', label: chosen })
      }}
    >
      {
        {
          camera: 'Read from the connected camera.',
          user: `${path} to see its version.`,
          card: `The update file on the SD card has this version. ${path} to see the version. If it is another one, select it here.`,
          oldest: select,
          newest: select,
        }[from]
      }
    </FirmwareSelect>
  )
}

function StartStep(props: {
  zip: boolean
  onZip: (zip: boolean) => void
  cards: Card[]
  card: string
  onCard: (card: string) => void
  onNext: () => void
  ready: boolean
  /** The next button's label; default Next. */
  next?: string
  onBack?: () => void
}) {
  return (
    <Step
      title="Where to put the files"
      actions={
        <>
          {props.onBack && <BackButton onClick={props.onBack} />}
          <button type="button" disabled={!props.ready} onClick={props.onNext} className={primary}>
            {props.next ?? 'Next'}
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <Choice
          group="output"
          title="Write to an SD card"
          checked={!props.zip}
          onChoose={() => {
            props.onZip(false)
          }}
        >
          <div className="mt-4 space-y-2 pl-7 text-sm">
            {props.cards.length > 0 ? (
              <>
                <label htmlFor="card" className="block font-bold">
                  Card
                </label>
                <select
                  id="card"
                  value={props.card}
                  onChange={(event) => {
                    props.onCard(event.target.value)
                  }}
                  className="border-ink w-full border bg-white px-2 py-2"
                >
                  {props.card === '' && <option value="" disabled />}
                  {props.cards.map((c) => (
                    <option key={c.path} value={c.path}>
                      {cardLabel(c, props.cards)}
                    </option>
                  ))}
                </select>
              </>
            ) : (
              <>
                <p className="flex items-center gap-x-2">
                  <ArrowPathIcon aria-hidden="true" className="size-4 animate-spin" />
                  Insert the camera&apos;s SD card.
                </p>
                <p className="text-ink-soft">
                  If your computer has no card slot, connect the camera by USB and select Storage on the camera.
                </p>
              </>
            )}
          </div>
        </Choice>
        <Choice
          group="output"
          title="Download a zip"
          checked={props.zip}
          onChoose={() => {
            props.onZip(true)
          }}
        />
      </div>
    </Step>
  )
}

/** What the Other options' stabilizer choice makes, as the Build and Install steps name it. */
const NO_STABILIZER = 'EPM2Mod with IBIS disabled'

/** The Other options of the EPM2Mod choice: open at first when the option is on; the summary says when it is on. */
function StabilizerOption(props: { on: boolean; onChange: (on: boolean) => void }) {
  const id = useId()
  const [open, setOpen] = useState(props.on)
  return (
    <div className="mt-3 ml-7">
      <details
        open={open}
        onToggle={(event) => {
          setOpen(event.currentTarget.open)
        }}
      >
        <summary className="cursor-pointer text-sm font-bold">
          {props.on ? 'Other options: IBIS disabled' : 'Other options'}
        </summary>
        <div className="mt-2 flex items-start gap-x-3">
          <input
            id={id}
            type="checkbox"
            aria-describedby={`${id}-line`}
            checked={props.on}
            onChange={(event) => {
              props.onChange(event.target.checked)
            }}
            className="accent-ink mt-1 size-4"
          />
          <div>
            <label htmlFor={id} className="block cursor-pointer text-sm">
              Disable IBIS
            </label>
            <p id={`${id}-line`} className="text-ink-soft text-sm">
              Select this if your camera&apos;s image stabilizer is broken. It disables IBIS everywhere so the camera
              starts faster without a blinking IS icon.
            </p>
          </div>
        </div>
      </details>
      {!open && <p className="text-ink-soft text-sm">Disable IBIS</p>}
    </div>
  )
}

function FirmwareStep(props: {
  firmware: Install
  onFirmware: (firmware: Install) => void
  noStabilizer: boolean
  onNoStabilizer: (on: boolean) => void
  onBack: () => void
  onNext: () => void
}) {
  return (
    <Step
      title="Choose what to install"
      actions={
        <>
          <BackButton onClick={props.onBack} />
          <button type="button" onClick={props.onNext} className={primary}>
            Next
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <Choice
          group="firmware"
          title="EPM2Mod"
          line="Install the EPM2Mod firmware and film simulations."
          checked={props.firmware === 'epm2mod'}
          onChoose={() => {
            props.onFirmware('epm2mod')
          }}
        >
          <StabilizerOption on={props.noStabilizer} onChange={props.onNoStabilizer} />
        </Choice>
        <Choice
          group="firmware"
          title="Film simulations only"
          line="Change your film simulations or restore the Olympus art filters (requires EPM2Mod on the camera)."
          checked={props.firmware === 'films'}
          onChoose={() => {
            props.onFirmware('films')
          }}
        />
        <Choice
          group="firmware"
          title="Olympus original"
          line="Remove EPM2Mod and revert to the stock firmware."
          checked={props.firmware === 'original'}
          onChoose={() => {
            props.onFirmware('original')
          }}
        />
      </div>
    </Step>
  )
}

/** A firmware that cannot load the film simulations: nothing to choose before the update. */
function TooOld(props: { label: string; version: ReactNode; onBack?: () => void; onUpdate: () => void }) {
  return (
    <Step
      title="Update EPM2Mod first"
      actions={
        <>
          {props.onBack && <BackButton onClick={props.onBack} />}
          <button type="button" onClick={props.onUpdate} className={primary}>
            Update EPM2Mod
          </button>
        </>
      }
    >
      <p role="alert">
        EPM2Mod {props.label} is too old for these film simulations. Update EPM2Mod on your camera, then choose them.
      </p>
      {props.version}
    </Step>
  )
}

function FilmsStep(props: {
  zip: boolean
  /** Only the film file is written: the editor opens at once, for a camera that has film simulations already. */
  only: boolean
  looks: Looks
  customizing: boolean
  onCustomize: (on: boolean) => void
  onBuild: (films: FilmChoice) => void
  onBack: () => void
  /** The camera runs EPM2Mod, so it can hold the user's own film simulations (runsEpm2mod). */
  keeps: boolean
  onUpdate: () => void
  /** The version of the camera's firmware, to select when only the film file is written. */
  version: ReactNode
  reads: Firmware
}) {
  const customize = (
    <button
      type="button"
      onClick={() => {
        props.onCustomize(true)
      }}
      className={secondary}
    >
      Customize
    </button>
  )
  const build = (films: FilmChoice, label: string, className: string) => (
    <button
      type="button"
      onClick={() => {
        props.onBuild(films)
      }}
      className={className}
    >
      {label}
    </button>
  )
  if (!props.customizing && !props.only && props.keeps)
    return (
      <Step
        title="Film simulations"
        actions={
          <>
            <BackButton onClick={props.onBack} />
            {customize}
            {build('keep', "Keep the camera's film simulations", primary)}
          </>
        }
      >
        <p>Your camera already has EPM2Mod: keep its film simulations, or select Customize to replace all 12.</p>
      </Step>
    )
  // no reading rules out that the camera holds the user's own film simulations, so ask
  if (!props.customizing && !props.only)
    return (
      <Step
        title="Does your camera already have EPM2Mod?"
        actions={
          <>
            <BackButton onClick={props.onBack} />
            {customize}
          </>
        }
      >
        <p>
          If you are not sure, go to {FIRMWARE_PATH} on the camera. If the Body line has EPM2Mod and a date, select Yes.
          If it has only a number such as 1.6, select No.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          {build('keep', 'Yes, keep its film simulations', secondary)}
          {build('default', 'No, this is the first install', secondary)}
        </div>
        <ArtMenu title="A first install adds these film simulations" slots={DEFAULT_MENU} />
        <p>To choose the 12 film simulations yourself, select Customize.</p>
        <FilmCredit />
      </Step>
    )
  if (props.reads.level === 0)
    return <TooOld label={props.reads.label} version={props.version} onBack={props.onBack} onUpdate={props.onUpdate} />
  const { looks } = props
  return (
    <Step
      title={props.only ? 'Choose the film simulations' : 'Customize the film simulations'}
      actions={
        <>
          <BackButton
            onClick={() => {
              if (props.only) props.onBack()
              else props.onCustomize(false)
            }}
          />
          <button
            type="button"
            onClick={() => {
              props.onBuild('custom')
            }}
            className={primary}
          >
            {writeLabel(props.zip)}
          </button>
        </>
      }
    >
      {props.version}
      {props.only && <p>{REPLACES}</p>}
      <div className="sticky top-0 z-10 -mx-4 bg-white px-4 py-2">
        <div className="max-w-md">
          <StripPreview art={looks.selected + 1} filmId={looks.items[looks.selected]?.filmId ?? null} />
        </div>
      </div>
      <HiddenFilms looks={looks} />
      <MenuEditor looks={looks} />
      <FilmCredit />
    </Step>
  )
}

function BuildStep(props: {
  job: Job | null
  firmware: Install
  noStabilizer: boolean
  onRetry: () => void
  onBack: () => void
}) {
  const { job } = props
  const failed = job?.error != null
  const list = stages(job, props.firmware)
  const doneCount = list.filter(
    (stage) => job !== null && job.step >= stage.step && (stage.step < job.steps || (job.done && !failed)),
  ).length
  const title = { original: 'Getting the original firmware', epm2mod: 'Building', films: 'Writing' }[props.firmware]
  const failedTitle =
    doneCount === list.length - 1
      ? job?.card == null
        ? 'Could not create the zip'
        : 'Could not write to the SD card'
      : doneCount === 0
        ? 'Could not download the firmware'
        : 'Could not build the firmware'
  return (
    <Step
      title={failed ? failedTitle : title}
      actions={
        failed && (
          <>
            <BackButton onClick={props.onBack} />
            <button type="button" onClick={props.onRetry} className={primary}>
              Try again
            </button>
          </>
        )
      }
    >
      {props.noStabilizer && <p className="font-bold">{NO_STABILIZER}.</p>}
      <ol aria-label="Progress" aria-live="polite" className="space-y-2">
        {list.map((stage, index) => {
          const state = index < doneCount ? 'done' : index === doneCount ? (failed ? 'failed' : 'now') : 'later'
          const style = { done: '', now: 'font-bold', failed: 'font-bold', later: 'text-muted' }[state]
          return (
            <li key={stage.step} className={`flex items-center gap-x-2 ${style}`}>
              <span aria-hidden="true" className="inline-flex w-4 justify-center">
                {state === 'now' ? (
                  <ArrowPathIcon className="size-4 animate-spin" />
                ) : (
                  { done: '✓', failed: '✗', later: '·' }[state]
                )}
              </span>
              {stage.label}
            </li>
          )
        })}
      </ol>
      {failed ? (
        <p role="alert" className="border-ink border-l-4 pl-3 text-sm whitespace-pre-wrap">
          {job.error}
        </p>
      ) : (
        <p className="text-ink-soft text-sm">
          {props.firmware !== 'films' && 'This takes about a minute. '}
          {job?.card != null && 'Do not remove the SD card.'}
        </p>
      )}
    </Step>
  )
}

/** The steps on the camera come from the server (`epm2mod serve`), the same as the command line prints. */
function InstallStep(props: {
  job: Job
  noStabilizer: boolean
  onZip: () => void
  /** Home, beside the last button; none when the last button goes home itself. */
  onRestart?: () => void
  onFinish: () => void
  /** After Home, what to select to change only the film simulations. */
  filmsPath?: string
  /** Opened from the webcam's firmware screen: the last button leads back to it instead of closing the app. */
  onBackToWebcam?: () => void
  /** The last button's label; default Close the installer. */
  finishLabel?: string
}) {
  const { job } = props
  const zip = job.card === null
  const films = job.firmware === 'films'
  const what = props.noStabilizer
    ? `${NO_STABILIZER} is`
    : {
        original: 'Original Olympus firmware is',
        epm2mod: 'EPM2Mod is',
        // a job whose slots are not listed wrote the chosen film simulations
        films:
          job.slots.length === 0 || job.slots.some((slot) => slot.film !== null)
            ? 'The film simulations are'
            : 'The Olympus art filters are',
      }[job.firmware]
  const steps = listed(job.camera_steps)
  return (
    <Step
      title={films ? 'Load on the camera' : 'Install on the camera'}
      actions={
        <>
          {props.onRestart && (
            <button type="button" onClick={props.onRestart} className={secondary}>
              Home
            </button>
          )}
          {props.onBackToWebcam ? (
            <button type="button" onClick={props.onBackToWebcam} className={primary}>
              Back to the webcam setup
            </button>
          ) : (
            <button type="button" onClick={props.onFinish} className={primary}>
              {props.finishLabel ?? 'Close the installer'}
            </button>
          )}
        </>
      }
    >
      <p className="font-bold">
        {zip
          ? props.noStabilizer
            ? `The zip with ${NO_STABILIZER} is ready.`
            : 'The zip is ready.'
          : `${what} on the SD card.`}
      </p>
      {zip && (
        <button type="button" onClick={props.onZip} className={`${primary} w-full`}>
          <ArrowDownTrayIcon aria-hidden="true" className="size-5" />
          Download {ZIP_NAME}
        </button>
      )}
      <Suspense fallback={<p className="text-muted">Loading…</p>}>
        <ol aria-label="Install steps" className="list-decimal space-y-2 pl-5">
          {steps.map((step) =>
            step === 'flash' ? (
              <li key="flash" className="space-y-2">
                <p>Update the camera&apos;s firmware:</p>
                <FlashSteps />
              </li>
            ) : step.id === 'check-firmware' ? (
              <li key={step.id} className="space-y-2">
                <p>{step.text}</p>
                <div className="max-w-xs">
                  <FlashDrawing step={FIND_MENU} />
                </div>
              </li>
            ) : (
              <li key={step.id}>
                {step.text}
                {films && step.id === 'load-films' && ' If there is no Load Looks row, install EPM2Mod first.'}
              </li>
            ),
          )}
        </ol>
      </Suspense>
      {job.slots.length > 0 && <ArtMenu title="The ART menu after Load Looks" slots={job.slots} />}
      {job.firmware === 'epm2mod' && job.slots.length === 0 && (
        <p>
          Your camera&apos;s film simulations stay as they are. If you want their newest versions, finish the update
          first. Then select Home and {props.filmsPath}, and choose your film simulations again. Your new choice
          replaces all 12 entries of the ART menu.
        </p>
      )}
      <p className="text-ink-soft text-sm">
        <a className="hover:text-ink underline" href={HELP}>
          Install guide
        </a>
      </p>
    </Step>
  )
}

/** Firmware mode: the installer's steps. Its state lives in App, so a switch to the webcam and back keeps it. */
function Installer(props: {
  state: State
  dispatch: (action: Action) => void
  onLock: (why: '' | 'busy') => void
  /** Home also goes back to the first screen, where there is one. */
  onHome?: () => void
  onBackToWebcam?: () => void
  /** The installer's build, null until the server has said it. */
  build: Build | null
  version: Version
  onVersion: (action: VersionAction) => void
}) {
  const { state, dispatch, build, version, onVersion } = props
  const cardFirmware = cardOf(state)
  // a look pack beside the firmware is for that firmware, a look pack alone for the one that the camera has
  const reads =
    state.firmware === 'films' || build === null ? chosenFirmware(version, cardFirmware, build ?? undefined) : build
  const looks = useLooks(presetSlots, NO_CUSTOM, Math.max(reads.level, 1))
  const { step, firmware, zip, card, job, problem } = state
  const running = job !== null && !job.done
  const { onLock } = props
  useEffect(() => {
    onLock(running ? 'busy' : '')
  }, [onLock, running])
  // a page opened (or reloaded) while the server writes shows that job
  useEffect(() => {
    api.job().then(
      (current) => {
        if (current) dispatch({ type: 'resume', job: current })
      },
      () => undefined,
    )
  }, [dispatch])
  const flow = FLOWS[firmware]
  const fail = (error: unknown) => {
    dispatch({ type: 'problem', problem: message(error) })
  }
  const go = (to: (typeof flow)[number]) => {
    dispatch({ type: 'go', step: to })
  }

  const refreshCards = useCallback(() => {
    return api.cards().then(
      (found) => {
        dispatch({ type: 'cards', cards: found })
      },
      (error: unknown) => {
        dispatch({ type: 'problem', problem: message(error) })
      },
    )
  }, [dispatch])

  useEffect(() => {
    void refreshCards()
  }, [refreshCards])

  // the camera has another version after this install
  const flashes = firmware !== 'films' && job?.done === true && job.error === null
  useEffect(() => {
    if (flashes) onVersion({ type: 'flashed' })
  }, [onVersion, flashes])

  // on the first screen, look for cards every 2 seconds
  useInterval(refreshCards, step === 'start' && !zip ? 2000 : null)

  useInterval(
    useCallback(() => {
      return api.job().then(
        (next) => {
          dispatch({ type: 'job', job: next })
        },
        (error: unknown) => {
          dispatch({ type: 'problem', problem: message(error) })
        },
      )
    }, [dispatch]),
    running ? 500 : null,
  )

  const startBuild = (films: FilmChoice) => {
    if (!canMake(state)) return
    // a look pack names all 12 slots, so 12 Olympus art filters are a look pack too; no choices: no look pack
    const wanted = { keep: [], default: DEFAULT_CHOICES, custom: choicesOf(looks.items) }[films]
    dispatch({ type: 'make', films })
    const options = firmware === 'films' ? { cameraFirmware: reads.label } : { noStabilizer: noStabilizer(state) }
    api.make(firmware, wanted, zip ? null : card, options).then(
      (started) => {
        dispatch({ type: 'job', job: started })
      },
      (error: unknown) => {
        dispatch({ type: 'refused', problem: message(error) })
      },
    )
  }

  const downloadZip = () => {
    api.zip().then((blob) => {
      save(blob, ZIP_NAME)
    }, fail)
  }

  if (state.finished)
    return (
      <main className="mx-auto max-w-3xl px-4 py-10">
        <Step title="Installation complete">
          <p>You can close this tab.</p>
        </Step>
      </main>
    )

  return (
    <main className="mx-auto max-w-3xl space-y-10 px-4 py-10">
      <Timeline
        steps={labels(firmware)}
        current={flow.indexOf(step)}
        canGo={(index) => {
          const to = flow[index]
          return to !== undefined && onTimeline(state, to)
        }}
        onGo={(index) => {
          const to = flow[index]
          if (to) go(to)
        }}
      />

      {problem && (
        <p role="alert" className="border-ink border-l-4 pl-3 text-sm">
          {problem}
        </p>
      )}

      {step === 'start' && (
        <StartStep
          zip={zip}
          onZip={(on) => {
            dispatch({ type: 'zip', zip: on })
          }}
          cards={state.cards}
          card={card}
          onCard={(path) => {
            dispatch({ type: 'card', card: path })
          }}
          onNext={() => {
            go('firmware')
          }}
          ready={build !== null && startReady(state)}
        />
      )}
      {step === 'firmware' && (
        <FirmwareStep
          firmware={firmware}
          onFirmware={(next) => {
            dispatch({ type: 'firmware', firmware: next })
          }}
          noStabilizer={state.noStabilizer}
          onNoStabilizer={(on) => {
            dispatch({ type: 'noStabilizer', on })
          }}
          onBack={() => {
            go('start')
          }}
          onNext={() => {
            if (firmware === 'original') startBuild('keep')
            else go('films')
          }}
        />
      )}
      {step === 'films' && (
        <FilmsStep
          zip={zip}
          only={firmware === 'films'}
          looks={looks}
          customizing={state.customizing}
          onCustomize={(on) => {
            dispatch({ type: 'customize', on })
          }}
          onBuild={startBuild}
          onBack={() => {
            go('firmware')
          }}
          keeps={runsEpm2mod(version)}
          onUpdate={() => {
            dispatch({ type: 'firmware', firmware: 'epm2mod' })
            go('firmware')
          }}
          version={
            firmware === 'films' &&
            build &&
            !(reads.level === 0 && version.camera) && (
              <CameraFirmware version={version} card={cardFirmware} build={build} dispatch={onVersion} />
            )
          }
          reads={reads}
        />
      )}
      {step === 'build' && (
        <BuildStep
          job={job}
          firmware={firmware}
          noStabilizer={noStabilizer(state)}
          onRetry={() => {
            startBuild(state.films)
          }}
          onBack={() => {
            go(firmware === 'original' ? 'firmware' : 'films')
          }}
        />
      )}
      {step === 'install' && job && (
        <InstallStep
          job={job}
          noStabilizer={noStabilizer(state)}
          onZip={downloadZip}
          onFinish={() => {
            api.quit().then(() => {
              // the browser opened this tab, so it lets the page close it; the message is for a browser that does not
              window.close()
              dispatch({ type: 'finished' })
            }, fail)
          }}
          onRestart={() => {
            dispatch({ type: 'restart' })
            props.onHome?.()
          }}
          filmsPath={props.onHome ? TOOL_TITLES.looks : 'Film simulations only in step 2'}
          onBackToWebcam={props.onBackToWebcam}
        />
      )}
    </main>
  )
}

/** The Film simulations tool: choose the ART menu, write the look pack to a card or a zip, then load it on the camera
 * (looksFlow.ts). Its state lives in App, so a switch to another tool and back keeps it. */
function LooksTool(props: {
  state: LooksState
  dispatch: (action: LooksAction) => void
  looks: Looks
  /** The connected camera's build label (`GET /api/tether`). */
  label: string | null | undefined
  onLock: (why: '' | 'busy') => void
  onFirmware: () => void
  onHome: () => void
  build: Build | null
  version: Version
  /** The firmware that the look pack is for (chosenFirmware). */
  reads: Firmware
  onVersion: (action: VersionAction) => void
}) {
  const { state, dispatch, looks, onLock, build, version, reads } = props
  const busy = looksWriting(state)
  useEffect(() => {
    onLock(busy ? 'busy' : '')
  }, [onLock, busy])
  useEffect(() => {
    api.job().then(
      (current) => {
        if (current) dispatch({ type: 'resume', job: current })
      },
      () => undefined,
    )
  }, [dispatch])
  const refreshCards = useCallback(() => {
    return api.cards().then(
      (cards) => {
        dispatch({ type: 'cards', cards })
      },
      () => undefined,
    )
  }, [dispatch])
  useEffect(() => {
    void refreshCards()
  }, [refreshCards])
  useInterval(refreshCards, state.step === 'choose' || state.step === 'where' ? 2000 : null)
  useInterval(
    useCallback(() => {
      return api.job().then(
        (job) => {
          dispatch({ type: 'job', job })
        },
        () => undefined,
      )
    }, [dispatch]),
    busy ? 500 : null,
  )
  const write = () => {
    if (!canStartWrite(state)) return
    dispatch({ type: 'write' })
    api.make('films', choicesOf(looks.items), state.zip ? null : state.card, { cameraFirmware: reads.label }).then(
      (job) => {
        dispatch({ type: 'job', job })
      },
      (error: unknown) => {
        dispatch({ type: 'refused', problem: message(error) })
      },
    )
  }
  const firmware = firmwareLine(props.label)
  const current = LOOKS_STEPS.findIndex((s) => s.id === state.step)
  return (
    <main className="mx-auto max-w-3xl space-y-10 px-4 py-10">
      <Timeline
        steps={LOOKS_STEPS.map((s) => s.label)}
        current={current}
        canGo={(index) => index === 0 && state.step === 'where'}
        onGo={() => {
          dispatch({ type: 'back' })
        }}
      />
      {state.problem && (
        <p role="alert" className="border-ink border-l-4 pl-3 text-sm">
          {state.problem}
        </p>
      )}
      {state.step === 'choose' && reads.level === 0 && (
        <TooOld
          label={reads.label}
          version={
            build &&
            !version.camera && (
              <CameraFirmware version={version} card={cardOf(state)} build={build} dispatch={props.onVersion} />
            )
          }
          onUpdate={props.onFirmware}
        />
      )}
      {state.step === 'choose' && reads.level > 0 && (
        <Step
          title="Choose the film simulations"
          actions={
            <button
              type="button"
              onClick={() => {
                dispatch({ type: 'next' })
              }}
              className={primary}
            >
              Next
            </button>
          }
        >
          {firmware && (
            <p role="status" className={firmware.install ? 'border-ink border-l-4 pl-3 font-bold' : ''}>
              {firmware.line}
            </p>
          )}
          {firmware?.install && (
            <button type="button" onClick={props.onFirmware} className={secondary}>
              {TOOL_TITLES.firmware}
            </button>
          )}
          {build && <CameraFirmware version={version} card={cardOf(state)} build={build} dispatch={props.onVersion} />}
          <p>{REPLACES}</p>
          <div className="sticky top-0 z-10 -mx-4 bg-white px-4 py-2">
            <div className="max-w-md">
              <StripPreview art={looks.selected + 1} filmId={looks.items[looks.selected]?.filmId ?? null} />
            </div>
          </div>
          <HiddenFilms looks={looks} />
          <MenuEditor looks={looks} />
          <FilmCredit />
        </Step>
      )}
      {state.step === 'where' && (
        <>
          <StartStep
            zip={state.zip}
            onZip={(zip) => {
              dispatch({ type: 'zip', zip })
            }}
            cards={state.cards}
            card={state.card}
            onCard={(card) => {
              dispatch({ type: 'card', card })
            }}
            onNext={write}
            ready={canWrite(state) && reads.level > 0}
            next={writeLabel(state.zip)}
            onBack={() => {
              dispatch({ type: 'back' })
            }}
          />
        </>
      )}
      {state.step === 'writing' && (
        <BuildStep
          job={state.job}
          firmware="films"
          noStabilizer={false}
          onRetry={write}
          onBack={() => {
            dispatch({ type: 'back' })
          }}
        />
      )}
      {state.step === 'load' && state.job && (
        <InstallStep
          job={state.job}
          noStabilizer={false}
          onZip={() => {
            api.zip().then(
              (blob) => {
                save(blob, ZIP_NAME)
              },
              (error: unknown) => {
                dispatch({ type: 'problem', problem: message(error) })
              },
            )
          }}
          onFinish={props.onHome}
          finishLabel="Done"
        />
      )}
    </main>
  )
}

/** What the first screen needs: whether the webcam can be set up here, whether it is, and whether the server writes
 * firmware (then the installer opens on it). */
async function probe(): Promise<{
  webcamHere: boolean
  suggest: Suggest
  writing?: Tool
  device?: DeviceServer | null
}> {
  const job = await api.job().catch(() => null)
  // a look pack alone is the Film simulations tool's job; any other is the installer's
  const writing = job === null || job.done ? undefined : job.firmware === 'films' ? 'looks' : 'firmware'
  // the server is on this computer: a call that does not get through is tried again, so one slow start does not hide
  // the webcam; an answer, also an error, counts
  let webcam: WebcamServer | null | undefined
  for (let i = 0; i < 5 && webcam === undefined; i += 1) {
    if (i > 0) await new Promise((done) => setTimeout(done, 1000))
    webcam = await api.webcam().catch((error: unknown) => (error instanceof TypeError ? undefined : null))
  }
  if (!webcam || webcam.status === 'unavailable') return { webcamHere: false, suggest: '', writing }
  const device = await api.device().catch(() => null)
  return { webcamHere: true, suggest: device && installed(device) ? 'set-up' : '', writing, device }
}

/** The first screen: one card for each tool offered here. Once the webcam is set up, its card says so, with what is
 * left to do, and offers to remove it. */
function Chooser({
  tools: offered,
  suggest,
  device,
  onChoose,
}: {
  tools: Tool[]
  suggest: Suggest
  /** The latest `GET /api/camera-device`. */
  device: DeviceServer | null
  onChoose: (mode: Tool) => void
}) {
  const [removing, setRemoving] = useState(false)
  const card = (mode: Tool, line: string) => (
    <button
      type="button"
      onClick={() => {
        onChoose(mode)
      }}
      className="hover:border-ink border-rule w-full border p-5 text-left"
    >
      <span className="flex items-center gap-x-4">
        <span className="flex-1">
          <span className="font-display text-xl font-extrabold">{TOOL_TITLES[mode]}</span>
          <span className="text-ink-soft mt-1 block">{line}</span>
        </span>
        <ChevronRightIcon aria-hidden="true" className="size-6 shrink-0" />
      </span>
    </button>
  )
  return (
    <main className="mx-auto max-w-3xl px-4 py-10">
      <Step title="What do you want to do?">
        <div className="space-y-3">
          {card('firmware', "Put EPM2Mod on the camera, or go back to Olympus's firmware.")}
          {card(
            'looks',
            "Choose the 12 film simulations for the camera's ART menu, or restore Olympus's art filters. Requires EPM2Mod on the camera.",
          )}
          {suggest === 'set-up' && device ? (
            <WebcamCard
              device={device}
              onSetUp={() => {
                onChoose('webcam')
              }}
              onRemove={() => {
                setRemoving(true)
              }}
            />
          ) : (
            card(
              'webcam',
              'Use your camera as a webcam over its USB cable in video apps. Requires EPM2Mod firmware on the camera.',
            )
          )}
          {removing && suggest === '' && device && (
            <div className="border-rule border-l-4 pl-4">
              <p role="status">
                {device.status === 'off'
                  ? 'The webcam has been removed. Quit and reopen your video apps to refresh their camera lists.'
                  : device.status === 'error'
                    ? removalProblem(device.error)
                    : 'Removing the webcam…'}
              </p>
              {device.status === 'error' && (
                <button
                  type="button"
                  className={`${secondary} mt-3`}
                  onClick={() => {
                    void api.deviceAction('remove').catch(() => undefined)
                  }}
                >
                  Try again
                </button>
              )}
            </div>
          )}
          {offered.includes('tether') && card('tether', 'Copy each photo to a folder on your Mac as you shoot.')}
          <p className="text-ink-soft text-sm">
            Help:{' '}
            {offered.map((tool, i) => (
              <span key={tool}>
                {i > 0 && ' · '}
                <a className="underline" href={TOOL_HELP[tool]} target="_blank" rel="noreferrer">
                  {TOOL_TITLES[tool]}
                </a>
              </span>
            ))}
          </p>
        </div>
      </Step>
    </main>
  )
}

const CARD_BUTTONS = {
  on: ['Update the webcam', 'Try again'],
  'menubar-on': ['Start the menu bar app'],
  setup: ['Finish the setup'],
}

/** The webcam's card once it is set up: what to do every day or what is left, and Remove. */
function WebcamCard({
  device,
  onSetUp,
  onRemove,
}: {
  device: DeviceServer
  onSetUp: () => void
  onRemove: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const send = (action: 'on' | 'menubar-on' | 'remove') => {
    if (busy) return
    setBusy(true)
    setError('')
    if (action === 'remove') onRemove()
    api.deviceAction(action).then(
      () => {
        setBusy(false)
      },
      (e: unknown) => {
        setBusy(false)
        setError(e instanceof Error ? e.message : String(e))
      },
    )
  }
  const { line, action } = webcamCardState(device)
  const label =
    action === 'on' ? CARD_BUTTONS.on[device.status === 'update' ? 0 : 1] : action && CARD_BUTTONS[action][0]
  return (
    <section aria-labelledby="webcam-card" className="border-ink border-2 p-5">
      <h2 id="webcam-card" className="font-display text-xl font-extrabold">
        {action ? 'The webcam is not ready' : 'The webcam is set up'}
      </h2>
      <p role="status" className={action ? 'mt-1 font-bold' : 'text-ink-soft mt-1'}>
        {line}
      </p>
      {error && (
        <p role="alert" className="mt-2">
          {error}
        </p>
      )}
      <div className="mt-3 flex flex-wrap gap-3">
        {action && (
          <button
            type="button"
            className={primary}
            disabled={busy}
            onClick={() => {
              if (action === 'setup') onSetUp()
              else send(action)
            }}
          >
            {label}
          </button>
        )}
        <button
          type="button"
          className={secondary}
          disabled={busy}
          onClick={() => {
            send('remove')
          }}
        >
          Remove the webcam
        </button>
      </div>
    </section>
  )
}

/** The local app: a choice of mode at launch, then the firmware installer or the webcam, one at a time. */
export default function App() {
  const [mode, dispatchMode] = useReducer(reduceMode, initialMode)
  // the webcam's state, live: the chooser's card and the menu's Start the menu bar app follow it
  const startingMenubar = useRef(false)
  const [device, setDevice] = useState<DeviceServer | null>(null)
  const [installer, dispatchInstaller] = useReducer(reduce, initial)
  const [looksState, dispatchLooks] = useReducer(reduceLooks, initialLooks)
  const [version, dispatchVersion] = useReducer(reduceVersion, initialVersion)
  const [build, setBuild] = useState<Build | null>(null)
  const reads = chosenFirmware(version, cardOf(looksState), build ?? undefined)
  const looks = useLooks(presetSlots, NO_CUSTOM, Math.max(reads.level, 1))
  const [label, setLabel] = useState<string | null | undefined>(null)

  useEffect(() => {
    api.build().then(setBuild, (error: unknown) => {
      dispatchInstaller({ type: 'problem', problem: message(error) })
    })
  }, [])
  useEffect(() => {
    void probe().then(({ device: first, ...found }) => {
      if (first) setDevice(first)
      dispatchMode({ type: 'probe', ...found })
    })
  }, [])
  useInterval(
    useCallback(() => {
      if (startingMenubar.current) return Promise.resolve()
      return api.device().then(
        (d) => {
          if (startingMenubar.current) return
          setDevice(d)
          dispatchMode({ type: 'suggest', suggest: installed(d) ? 'set-up' : '' })
        },
        () => undefined,
      )
    }, []),
    mode.webcamHere && mode.locked !== 'closed' ? 2000 : null,
  )
  const startMenubar = () => {
    if (startingMenubar.current) return
    startingMenubar.current = true
    api
      .deviceAction('menubar-on')
      .then(setDevice, () => undefined)
      .finally(() => {
        startingMenubar.current = false
      })
  }

  // tethered shooting is offered while the connected camera has it, or while a run goes
  const tetherHere = useCallback(() => {
    return api.tether().then(
      (run) => {
        dispatchMode({ type: 'tether', here: run.supported === true || tetherRunning(run) })
        setLabel(run.label)
        dispatchVersion({ type: 'camera', label: run.label ?? null })
      },
      () => undefined,
    )
  }, [])
  useEffect(() => {
    void tetherHere()
  }, [tetherHere])
  // not in the webcam setup: the label read would race the setup's camera check
  useInterval(tetherHere, mode.mode === 'loading' || mode.mode === 'webcam' || mode.locked === 'closed' ? null : 3000)

  // tell the server the page is open; it stops a few minutes after the page is closed. Two failed calls in a row:
  // the server has ended, and every screen says so
  useInterval(
    useCallback(() => {
      return api.ping().then(
        () => {
          dispatchMode({ type: 'ping', ok: true })
        },
        () => {
          dispatchMode({ type: 'ping', ok: false })
        },
      )
    }, []),
    pinging(mode) ? 10000 : null,
  )

  const tool = mode.mode === 'loading' || mode.mode === 'chooser' || mode.mode === 'gone' ? null : mode.mode
  const name = tool ? TOOL_TITLES[tool] : ''
  useEffect(() => {
    document.title = name ? `EPM2Mod ${name}` : 'EPM2Mod'
  }, [name])

  // after a change of mode, the new screen's heading takes the focus
  useEffect(() => {
    if (mode.mode !== 'loading') document.querySelector<HTMLElement>('main h1')?.focus()
  }, [mode.mode])

  const onLock = useCallback((why: ModeState['locked']) => {
    dispatchMode({ type: 'lock', why })
  }, [])

  return (
    <PageFrame
      subtitle={name}
      actions={mode.locked === 'busy' && <span className="text-ink-soft text-sm">Writing, please wait</span>}
      footer={tool === 'firmware' && FLASH_CREDIT}
      menu={
        tool &&
        hasMenu(mode) && (
          <AppMenu
            tools={tools(mode)}
            current={tool}
            canLeave={canLeave(mode)}
            home={mode.webcamHere ? canGoHome(mode) : undefined}
            onStartMenubar={mode.suggest === 'set-up' && device?.menubar === 'stopped' ? startMenubar : undefined}
            help={TOOL_HELP[tool]}
            onOpen={(to) => {
              dispatchMode({ type: 'open', mode: to })
            }}
            onHome={() => {
              dispatchMode({ type: 'home' })
              dispatchInstaller({ type: 'restart' })
            }}
          />
        )
      }
    >
      {mode.mode === 'gone' && (
        <main className="mx-auto max-w-3xl px-4 py-10">
          <Step title="EPM2Mod has closed">
            <p role="alert">
              {mode.webcamHere ? 'Reopen EPM2Mod from the Applications folder.' : 'Start EPM2Mod again.'} Close this tab
              when the new one opens.
            </p>
          </Step>
        </main>
      )}
      {mode.mode === 'chooser' && (
        <Chooser
          tools={tools(mode)}
          suggest={mode.suggest}
          device={device}
          onChoose={(to) => {
            dispatchMode({ type: 'choose', mode: to })
          }}
        />
      )}
      {mode.mode === 'firmware' && (
        <Installer
          state={installer}
          dispatch={dispatchInstaller}
          onLock={onLock}
          build={build}
          version={version}
          onVersion={dispatchVersion}
          onHome={() => {
            dispatchMode({ type: 'home' })
          }}
          onBackToWebcam={
            mode.fromWebcam
              ? () => {
                  dispatchMode({ type: 'open', mode: 'webcam' })
                }
              : undefined
          }
        />
      )}
      {mode.mode === 'webcam' && (
        <main className="mx-auto max-w-3xl px-4 py-10">
          <WebcamSetup
            onLock={onLock}
            onHome={() => {
              dispatchMode({ type: 'setupDone' })
            }}
            onFirmware={() => {
              // the firmware step at once when there is a card to write to; else the card step first
              dispatchMode({ type: 'firmwareForWebcam' })
              // the installer starts fresh: an earlier visit's Install or failed Build would refuse the firmware step
              dispatchInstaller({ type: 'restart' })
              api.cards().then(
                (cards) => {
                  dispatchInstaller({ type: 'cards', cards })
                  dispatchInstaller({ type: 'go', step: 'firmware' })
                },
                () => undefined,
              )
            }}
          />
        </main>
      )}
      {mode.mode === 'looks' && (
        <LooksTool
          state={looksState}
          dispatch={dispatchLooks}
          looks={looks}
          label={label}
          build={build}
          version={version}
          reads={reads}
          onVersion={dispatchVersion}
          onLock={onLock}
          onFirmware={() => {
            dispatchMode({ type: 'open', mode: 'firmware' })
          }}
          onHome={() => {
            dispatchLooks({ type: 'home' })
            dispatchMode({ type: 'home' })
          }}
        />
      )}
      {mode.mode === 'tether' && <TetherPage />}
    </PageFrame>
  )
}
