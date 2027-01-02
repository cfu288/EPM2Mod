import { lazy, Suspense, useCallback, useEffect, useId, useReducer, useRef, useState } from 'react'
import { ArrowDownTrayIcon, ArrowPathIcon, ChevronRightIcon } from '@heroicons/react/20/solid'
import {
  PRESET,
  choicesOf,
  filmById,
  firmwareOf,
  FilmCredit,
  FIND_MENU,
  FLASH_CREDIT,
  HiddenFilms,
  MenuEditor,
  PageFrame,
  presetSlots,
  registerFilm,
  REPO,
  save,
  slots,
  slotsOf,
  StripPreview,
  useLooks,
  type Film,
  type Looks,
} from '@epm2mod/ui'
import {
  api,
  type ArtSlot,
  type Build,
  type Card,
  type DeviceServer,
  type Firmware,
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
  canWrite as cardIn,
  FLOWS,
  initial,
  labels,
  noStabilizer,
  onTimeline,
  reduce,
  startReady,
  versionFor,
  type Action,
  type Base,
  type List,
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
import { Timeline } from './Timeline'
import { installed, removalProblem, webcamCardState } from './setupFlow'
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

/** The sessionStorage key of the job on the Install step: a reload of this tab comes back to it, until Home. */
const JOB = 'epm2mod-job'
const showed = (job: Job) => !job.done || sessionStorage.getItem(JOB) === String(job.job)

/** The user's own LUTs on the card, for the ART-menu editor. */
const ownFilms = (base: Base): Film[] =>
  base.own.map(({ choice: id, film, record }) => {
    const name = film ?? ''
    const about = { kind: 'Your own LUT', medium: '', note: '', license: '', custom: true }
    return { id, name, film: name, ...about, records: record === null ? [] : [record] }
  })

/** What the user sees while the job runs, and the step of the job (`steps` of `epm2mod serve`) that ends each one. */
function stages(job: Job | null, firmware: Firmware) {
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
function ArtMenu({ title, slots, updates }: { title: string; slots: ArtSlot[]; updates?: readonly string[] }) {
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
            {updates?.[slot.art - 1] && <span className="font-bold">{updates[slot.art - 1]}</span>}
          </li>
        ))}
      </ol>
    </section>
  )
}

/** A list of film simulations as the ART menu will show it. */
const menuOf = (choices: readonly string[]): ArtSlot[] =>
  choices.map((id, index) => ({
    art: index + 1,
    entry: slots[index]?.entry ?? '',
    film: id === 'olympus' ? null : filmById(id).name,
  }))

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
  firmware: Firmware
  onFirmware: (firmware: Firmware) => void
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
          line="Install the EPM2Mod firmware, and then load its film simulations."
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

function FilmsStep(props: {
  zip: boolean
  /** Only the film file is written: the editor opens at once, for a camera that has film simulations already. */
  only: boolean
  base: Base
  looks: Looks
  customizing: boolean
  onCustomize: (on: boolean, editing?: State['editing']) => void
  /** The files can be made now: the card is in. */
  ready: boolean
  onBuild: (list: List) => void
  onBack: () => void
}) {
  if (!props.customizing && !props.only) {
    const { fromCard, updates } = props.base
    const old = updates.some((update) => update !== '')
    const skip = (
      <button
        type="button"
        disabled={!props.ready}
        onClick={() => {
          props.onBuild('none')
        }}
        className={fromCard && !old ? primary : secondary}
      >
        {fromCard ? 'Keep current' : 'Skip'}
      </button>
    )
    return (
      <Step
        title={
          !fromCard
            ? 'Add film simulations?'
            : old
              ? 'Update your film simulations?'
              : 'Your film simulations are up to date'
        }
        actions={
          <>
            <BackButton onClick={props.onBack} />
            {skip}
            {(old || !fromCard) && (
              <button
                type="button"
                disabled={!props.ready}
                onClick={() => {
                  props.onBuild('base')
                }}
                className={primary}
              >
                {fromCard ? 'Update' : 'Add film simulations'}
              </button>
            )}
          </>
        }
      >
        <p>
          {!fromCard
            ? 'You can add these film simulations to the ART menu of your camera. After the firmware update, you load them on the camera, and they replace all 12 entries of the ART menu. If you skip this step, the ART menu stays as it is.'
            : old
              ? 'Some film simulations on your SD card have newer versions. If you select Update, load them on the camera after the firmware update. If you select Keep current, the film simulations in your camera stay as they are.'
              : 'The look pack on your SD card has the newest versions. The film simulations in your camera stay as they are.'}
        </p>
        <ArtMenu
          title={fromCard ? 'On your SD card' : 'The default film simulations'}
          slots={menuOf(props.base.choices)}
          updates={updates}
        />
        <p className="text-sm">
          To choose other film simulations,{' '}
          <button
            type="button"
            onClick={() => {
              props.onCustomize(true, 'base')
            }}
            className="underline"
          >
            edit this list
          </button>
          {fromCard && (
            <>
              {' '}
              or{' '}
              <button
                type="button"
                onClick={() => {
                  props.onCustomize(true, 'default')
                }}
                className="underline"
              >
                create a new one
              </button>{' '}
              from the defaults
            </>
          )}
          .
        </p>
        <FilmCredit />
      </Step>
    )
  }
  const { looks } = props
  return (
    <Step
      title="Choose the film simulations"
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
            disabled={!props.ready}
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
      {props.only && (
        <p>
          {props.base.fromCard && 'This list starts with the film simulations from your SD card. '}
          When you load this list on the camera, it replaces the ART menu.
        </p>
      )}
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
  firmware: Firmware
  noStabilizer: boolean
  /** Try again can start: the card is in. */
  ready: boolean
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
            <button type="button" disabled={!props.ready} onClick={props.onRetry} className={primary}>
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
  /** The card had a look pack before this job. */
  hadPack?: boolean
  onZip: () => void
  /** Home, beside the last button; none when the last button goes home itself. */
  onRestart?: () => void
  onFinish: () => void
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
              Back to the setup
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
      {job.firmware === 'epm2mod' && job.slots.length === 0 && (
        <p>
          Film simulations already in your camera keep working. To update them or add new ones, open the installer again
          and select Film simulations only.
          {props.hadPack &&
            ' The look pack on your SD card has not changed. To load it on a camera that does not have it yet, go to MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK.'}
        </p>
      )}
      {job.slots.length > 0 && <ArtMenu title="The ART menu after Load Looks" slots={job.slots} />}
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
  looks: Looks
  /** The installer's build, null until the server has said it. */
  build: Build | null
  /** The version of the camera that a look pack alone is for. */
  version: string | undefined
}) {
  const { state, dispatch, looks, build } = props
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
        if (current && showed(current)) dispatch({ type: 'resume', job: current })
      },
      () => undefined,
    )
  }, [dispatch])
  useEffect(() => {
    if (step === 'install' && job) sessionStorage.setItem(JOB, String(job.job))
  }, [step, job])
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

  // until the files are made, look for cards every 2 seconds
  useInterval(refreshCards, step === 'install' || running || zip ? null : 2000)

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

  const startBuild = (list: List) => {
    if (!canMake(state)) return
    // the look file names all 12 slots, so 12 Olympus art filters are a look file too
    const items = list === 'base' ? slotsOf(state.base.choices) : looks.items
    const wanted = firmware === 'original' || list === 'none' ? [] : choicesOf(items)
    dispatch({ type: 'make', list })
    const options = firmware === 'films' ? { cameraFirmware: props.version } : { noStabilizer: noStabilizer(state) }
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

      {step !== 'start' && step !== 'install' && !running && startReady(state) && !cardIn(state) && (
        <p role="alert" className="border-ink border-l-4 pl-3 text-sm">
          Put the SD card back to continue.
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
            if (firmware === 'original') startBuild('none')
            else go('films')
          }}
        />
      )}
      {step === 'films' && (
        <FilmsStep
          zip={zip}
          only={firmware === 'films'}
          base={state.base}
          looks={looks}
          customizing={state.customizing}
          onCustomize={(on, editing) => {
            dispatch({ type: 'customize', on, editing })
          }}
          ready={canMake(state)}
          onBuild={startBuild}
          onBack={() => {
            go('firmware')
          }}
        />
      )}
      {step === 'build' && (
        <BuildStep
          job={job}
          firmware={firmware}
          noStabilizer={noStabilizer(state)}
          ready={canMake(state)}
          onRetry={() => {
            startBuild(state.last)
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
          hadPack={state.base.fromCard}
          onZip={downloadZip}
          onFinish={() => {
            api.quit().then(() => {
              // the browser opened this tab, so it lets the page close it; the message is for a browser that does not
              window.close()
              dispatch({ type: 'finished' })
            }, fail)
          }}
          onRestart={() => {
            sessionStorage.removeItem(JOB)
            dispatch({ type: 'restart' })
            props.onHome?.()
          }}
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
  /** The version of the camera that the look pack is for. */
  version: string | undefined
  onLock: (why: '' | 'busy') => void
  onFirmware: () => void
  onHome: () => void
}) {
  const { state, dispatch, looks, onLock } = props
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
    api.make('films', choicesOf(looks.items), state.zip ? null : state.card, { cameraFirmware: props.version }).then(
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
      {state.step === 'choose' && (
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
          <p role="status" className={firmware.install ? 'border-ink border-l-4 pl-3 font-bold' : ''}>
            {firmware.line}
          </p>
          {firmware.install && (
            <button type="button" onClick={props.onFirmware} className={secondary}>
              {TOOL_TITLES.firmware}
            </button>
          )}
          <p>When you load this list on the camera, it replaces the ART menu.</p>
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
            ready={canWrite(state)}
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
          ready={canWrite(state)}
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
  // a finished job that this tab showed on the Install step is the installer's too
  const running = job?.firmware === 'films' ? 'looks' : 'firmware'
  const writing = job === null || !showed(job) ? undefined : job.done ? 'firmware' : running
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
              'Use your camera in video apps, or copy each photo to your Mac as you shoot. Requires EPM2Mod firmware on the camera.',
            )
          )}
          {removing && suggest === '' && device && (
            <div className="border-rule border-l-4 pl-4">
              <p role="status">
                {device.status === 'off'
                  ? 'Webcam and tethering have been removed. Quit and reopen your video apps to refresh their camera lists.'
                  : device.status === 'error'
                    ? removalProblem(device.error)
                    : 'Removing webcam and tethering…'}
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
        {action ? 'Webcam and tethering are not ready' : 'Webcam and tethering are set up'}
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
          Remove webcam and tethering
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
  const [label, setLabel] = useState<string | null | undefined>(null)
  const [build, setBuild] = useState<Build | null>(null)
  useEffect(() => {
    api.build().then(setBuild, (error: unknown) => {
      dispatchInstaller({ type: 'problem', problem: message(error) })
    })
  }, [])
  // the version that a look pack alone is for in each tool, and what it can use
  const version = (state: { cards: Card[]; card: string; zip: boolean }) =>
    build ? versionFor(label, state.zip ? undefined : state.cards.find((c) => c.path === state.card), build) : undefined
  const level = (of?: string) => Math.max(build && of ? firmwareOf(of, build).level : 1, 1)
  const { base } = installer
  const own = ownFilms(base)
  own.forEach(registerFilm)
  const looks = useLooks(presetSlots, [], level(version(looksState)))
  const installerLooks = useLooks(
    presetSlots,
    own,
    level(installer.firmware === 'films' ? version(installer) : build?.label),
  )
  const start = useRef(installerLooks.start)
  useEffect(() => {
    start.current(slotsOf(installer.editing === 'default' ? PRESET : base.choices))
  }, [base, installer.editing])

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

  // the camera's build label, for Film simulations
  const readLabel = useCallback(
    () =>
      api.cameraLabel().then(
        (answer) => {
          setLabel(answer.label)
        },
        () => undefined,
      ),
    [],
  )
  useEffect(() => {
    void readLabel()
  }, [readLabel])
  // not in the webcam setup: the label read would race the setup's camera check
  useInterval(readLabel, mode.mode === 'loading' || mode.mode === 'webcam' || mode.locked === 'closed' ? null : 3000)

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
              sessionStorage.removeItem(JOB)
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
          looks={installerLooks}
          build={build}
          version={version(installer)}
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
          version={version(looksState)}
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
    </PageFrame>
  )
}
