import { useCallback, useEffect, useId, useReducer, useState } from 'react'
import { ArrowDownTrayIcon, ArrowPathIcon, ChevronRightIcon } from '@heroicons/react/20/solid'
import {
  choicesOf,
  filmById,
  FilmCredit,
  FIND_MENU,
  FlashDrawing,
  FlashSteps,
  MenuEditor,
  PageFrame,
  PRESET,
  presetSlots,
  REPO,
  save,
  slots,
  StripPreview,
  useLooks,
  type Looks,
} from '@epm2mod/ui'
import { api, type ArtSlot, type Build, type Card, type Firmware, type Job } from './api'
import { FLOWS, initial, labels, noStabilizer, onTimeline, reduce, startReady, type Action, type State } from './flow'
import { canSwitch, initialMode, MODE_NAMES, reduceMode, type ModeState, type Suggest } from './mode'
import { Choice, primary, secondary, Step } from './parts'
import { TetherPage } from './Tether'
import { Timeline } from './Timeline'
import { deviceProblem, setUp } from './setupFlow'
import { WebcamSetup } from './WebcamSetup'

const ZIP_NAME = 'EPM2Mod-card.zip'

const HELP = `${REPO}/blob/main/docs/user/install.md`

function useInterval(fn: () => void, ms: number | null) {
  useEffect(() => {
    if (ms == null) return
    const timer = window.setInterval(fn, ms)
    return () => {
      window.clearInterval(timer)
    }
  }, [fn, ms])
}

/** A card in the list: its name, size and where it is mounted. */
const cardLabel = (c: Card) => `${c.name || 'SD card'} · ${String(Math.round(c.size / 1e9))} GB · ${c.path}`
const DEFAULT_CHOICES = choicesOf(presetSlots())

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

function StartStep(props: {
  zip: boolean
  onZip: (zip: boolean) => void
  cards: Card[]
  card: string
  onCard: (card: string) => void
  onNext: () => void
  ready: boolean
  /** Open the tether screen; undefined where tethering is not offered (it runs on macOS only). */
  onTether?: () => void
}) {
  return (
    <Step
      title="Where to put the files"
      actions={
        <button type="button" disabled={!props.ready} onClick={props.onNext} className={primary}>
          Next
        </button>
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
                      {cardLabel(c)}
                    </option>
                  ))}
                </select>
                {props.cards.length > 1 && (
                  <p className="text-ink-soft">
                    To identify your camera&apos;s SD card, remove it and see which entry disappears.
                  </p>
                )}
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
      {props.onTether && (
        <p className="text-sm">
          <button type="button" onClick={props.onTether} className="underline">
            Shoot tethered
          </button>
          : each photo you take lands on this computer. It needs the EPM2Mod USB developer build on the camera.
        </p>
      )}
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

function FilmsStep(props: {
  zip: boolean
  /** Only the film file is written: the editor opens at once, for a camera that has film simulations already. */
  only: boolean
  looks: Looks
  customizing: boolean
  onCustomize: (on: boolean) => void
  onBuild: (custom: boolean) => void
  onBack: () => void
}) {
  if (!props.customizing && !props.only)
    return (
      <Step
        title="Film simulations"
        actions={
          <>
            <BackButton onClick={props.onBack} />
            <button
              type="button"
              onClick={() => {
                props.onCustomize(true)
              }}
              className={secondary}
            >
              Customize
            </button>
            <button
              type="button"
              onClick={() => {
                props.onBuild(false)
              }}
              className={primary}
            >
              Use the default film simulations
            </button>
          </>
        }
      >
        <p>
          The default film simulations replace all 12 Olympus art filters. Select Customize to choose others or keep
          stock Olympus art filters.
        </p>
        <ArtMenu title="The default film simulations" slots={DEFAULT_MENU} />
        <FilmCredit />
      </Step>
    )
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
              props.onBuild(true)
            }}
            className={primary}
          >
            {props.zip ? 'Create zip' : 'Write to SD card'}
          </button>
        </>
      }
    >
      {props.only && <p>This list replaces the camera&apos;s ART menu.</p>}
      <div className="sticky top-0 z-10 -mx-4 bg-white px-4 py-2">
        <div className="max-w-md">
          <StripPreview art={looks.selected + 1} filmId={looks.items[looks.selected]?.filmId ?? null} />
        </div>
      </div>
      <MenuEditor looks={looks} />
      <FilmCredit />
    </Step>
  )
}

function BuildStep(props: {
  job: Job | null
  firmware: Firmware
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
  onRestart: () => void
  onFinish: () => void
  /** Opened from the webcam's firmware screen: the last button leads back to it instead of closing the app. */
  onBackToWebcam?: () => void
}) {
  const { job } = props
  const zip = job.card === null
  const films = job.firmware === 'films'
  const what = props.noStabilizer
    ? `${NO_STABILIZER} is`
    : {
        original: 'Original Olympus firmware is',
        epm2mod: 'EPM2Mod is',
        films: job.slots.some((slot) => slot.film !== null)
          ? 'The film simulations are'
          : 'The Olympus art filters are',
      }[job.firmware]
  const steps = listed(job.camera_steps)
  return (
    <Step
      title={films ? 'Load on the camera' : 'Install on the camera'}
      actions={
        <>
          <button type="button" onClick={props.onRestart} className={secondary}>
            Start over
          </button>
          {props.onBackToWebcam ? (
            <button type="button" onClick={props.onBackToWebcam} className={primary}>
              Back to the webcam setup
            </button>
          ) : (
            <button type="button" onClick={props.onFinish} className={primary}>
              Close the installer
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
            <li key={step.id}>{step.text}</li>
          ),
        )}
      </ol>
      {job.slots.length > 0 && <ArtMenu title="The ART menu after Load Looks" slots={job.slots} />}
      <p className="text-ink-soft text-sm">
        {films && 'If there is no Load Looks row, install EPM2Mod first. '}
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
  onTether: () => void
  onLock: (why: '' | 'busy') => void
  onBackToWebcam?: () => void
}) {
  const looks = useLooks(presetSlots)
  const { state, dispatch } = props
  const [build, setBuild] = useState<Build | null>(null)
  const [cards, setCards] = useState<Card[]>([])
  const { step, firmware, zip, card, job, problem } = state
  const running = job !== null && !job.done
  const { onLock } = props
  useEffect(() => {
    onLock(running ? 'busy' : '')
  }, [onLock, running])
  const flow = FLOWS[firmware]
  const fail = (error: unknown) => {
    dispatch({ type: 'problem', problem: message(error) })
  }
  const go = (to: (typeof flow)[number]) => {
    dispatch({ type: 'go', step: to })
  }

  const refreshCards = useCallback(() => {
    api.cards().then(
      (found) => {
        setCards(found)
        dispatch({ type: 'cards', cards: found })
      },
      (error: unknown) => {
        dispatch({ type: 'problem', problem: message(error) })
      },
    )
  }, [dispatch])

  // tethering is offered where the server says so (macOS); a server without it answers an error
  const [tether, setTether] = useState(false)
  useEffect(() => {
    api.tether().then(
      (run) => {
        setTether(run.available !== false)
      },
      () => {
        setTether(false)
      },
    )
  }, [])

  useEffect(() => {
    api.build().then(setBuild, (error: unknown) => {
      dispatch({ type: 'problem', problem: message(error) })
    })
    refreshCards()
  }, [dispatch, refreshCards])

  // on the first screen, look for cards every 2 seconds
  useInterval(refreshCards, step === 'start' && !zip ? 2000 : null)

  useInterval(
    useCallback(() => {
      api.job().then(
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

  const startBuild = (custom: boolean) => {
    // the firmware has Olympus's art filters: every EPM2Mod install gets a look file, loaded with Load Looks; it
    // names all 12 slots, so 12 Olympus art filters are a look file too
    const wanted = firmware === 'original' ? [] : custom ? choicesOf(looks.items) : DEFAULT_CHOICES
    dispatch({ type: 'make', custom })
    api.make(firmware, wanted, zip ? null : card, noStabilizer(state)).then(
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
          cards={cards}
          card={card}
          onCard={(path) => {
            dispatch({ type: 'card', card: path })
          }}
          onNext={() => {
            go('firmware')
          }}
          ready={build !== null && startReady(state)}
          onTether={tether ? props.onTether : undefined}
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
            if (firmware === 'original') startBuild(false)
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
        />
      )}
      {step === 'build' && (
        <BuildStep
          job={job}
          firmware={firmware}
          noStabilizer={noStabilizer(state)}
          onRetry={() => {
            startBuild(state.lastCustom)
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
          }}
          onBackToWebcam={props.onBackToWebcam}
        />
      )}
    </main>
  )
}

/** The page that `#page=tether` in the address opens, else the app's modes. */
const firstView = () =>
  new URLSearchParams(window.location.hash.slice(1)).get('page') === 'tether' ? 'tether' : 'modes'

/** What the first screen needs: whether the webcam can be set up here, and whether it is. */
async function probe(): Promise<{ webcamHere: boolean; suggest: Suggest }> {
  const webcam = await api.webcam().catch(() => null)
  if (webcam === null || webcam.status === 'unavailable') return { webcamHere: false, suggest: '' }
  const device = await api.device().catch(() => null)
  return { webcamHere: true, suggest: device && setUp({ device, menubar: device.menubar ?? 'off' }) ? 'set-up' : '' }
}

/** The header's switch to the other mode; grayed, with its reason, while something runs. */
function ModeSwitch({ mode, onSwitch }: { mode: ModeState; onSwitch: () => void }) {
  if ((mode.mode !== 'firmware' && mode.mode !== 'webcam') || !mode.webcamHere || mode.locked === 'closed') return null
  const other = mode.mode === 'firmware' ? 'webcam' : 'firmware'
  const reason = 'Writing, please wait'
  return (
    <>
      {!canSwitch(mode) && <span className="text-ink-soft text-sm">{reason}</span>}
      <button type="button" className="btn px-3 py-1 text-sm" disabled={!canSwitch(mode)} onClick={onSwitch}>
        Switch to {MODE_NAMES[other]}
      </button>
    </>
  )
}

/** The first screen: the two things a person opens EPM2Mod for. Once the webcam is set up, its card says so and
 * offers to remove it. */
function Chooser({
  suggest,
  onChoose,
  onRemoved,
}: {
  suggest: Suggest
  onChoose: (mode: 'firmware' | 'webcam') => void
  onRemoved: () => void
}) {
  const [removed, setRemoved] = useState(false)
  const card = (mode: 'firmware' | 'webcam', title: string, line: string) => (
    <button
      type="button"
      onClick={() => {
        onChoose(mode)
      }}
      className="hover:border-ink border-rule w-full border p-5 text-left"
    >
      <span className="flex items-center gap-x-4">
        <span className="flex-1">
          <span className="font-display text-xl font-extrabold">{title}</span>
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
          {card(
            'firmware',
            'Install or update firmware',
            "Put EPM2Mod on the camera, change its film simulations, or go back to Olympus's firmware.",
          )}
          {suggest === 'set-up' ? (
            <WebcamCard
              onRemoved={() => {
                setRemoved(true)
                onRemoved()
              }}
            />
          ) : (
            card(
              'webcam',
              'Set up the webcam',
              'Use your camera as a webcam over its USB cable in video apps. Requires EPM2Mod firmware on the camera.',
            )
          )}
          {removed && (
            <p role="status">
              The webcam has been removed. Quit and reopen your video apps to refresh their camera lists.
            </p>
          )}
        </div>
      </Step>
    </main>
  )
}

/** The webcam's card once it is set up: what to do every day, and Remove. */
function WebcamCard({ onRemoved }: { onRemoved: () => void }) {
  const [removing, setRemoving] = useState(false)
  const [error, setError] = useState('')
  const remove = () => {
    setRemoving(true)
    setError('')
    api.deviceAction('remove').then(
      () => undefined,
      (e: unknown) => {
        setRemoving(false)
        setError(e instanceof Error ? e.message : String(e))
      },
    )
  }
  // the card goes back to "Set up the webcam" once macOS has removed the camera
  useInterval(
    useCallback(() => {
      if (!removing) return
      api.device().then(
        (d) => {
          if (d.status === 'error') {
            setRemoving(false)
            setError(deviceProblem(d.error))
          } else if (d.status === 'off' && d.menubar !== 'on') onRemoved()
        },
        () => undefined,
      )
    }, [removing, onRemoved]),
    1000,
  )
  return (
    <section aria-labelledby="webcam-card" className="border-ink border-2 p-5">
      <h2 id="webcam-card" className="font-display text-xl font-extrabold">
        The webcam is set up
      </h2>
      <p className="text-ink-soft mt-1">
        Control the webcam from the video camera icon in the menu bar, and select EPM2Mod E-PM2 in any video app.
      </p>
      {error && (
        <p role="alert" className="mt-2">
          {error}
        </p>
      )}
      <button type="button" className={`${secondary} mt-3`} disabled={removing} onClick={remove}>
        {removing ? 'Removing…' : 'Remove the webcam'}
      </button>
    </section>
  )
}

/** The local app: a choice of mode at launch, then the firmware installer or the webcam, one at a time. */
export default function App() {
  const [view, setView] = useState<'modes' | 'tether'>(firstView)
  const [mode, dispatchMode] = useReducer(reduceMode, initialMode)
  const [installer, dispatchInstaller] = useReducer(reduce, initial)

  useEffect(() => {
    void probe().then((found) => {
      dispatchMode({ type: 'probe', ...found })
    })
  }, [])

  // tell the server the page is open; it stops a few minutes after the page is closed
  useInterval(
    useCallback(() => {
      api.ping().catch(() => undefined)
    }, []),
    10000,
  )

  const name = mode.mode === 'firmware' || mode.mode === 'webcam' ? MODE_NAMES[mode.mode] : ''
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
  const onRemoved = useCallback(() => {
    dispatchMode({ type: 'suggest', suggest: '' })
  }, [])

  if (view === 'tether')
    return (
      <TetherPage
        onBack={() => {
          setView('modes')
        }}
      />
    )

  return (
    <PageFrame
      subtitle={name}
      actions={
        <ModeSwitch
          mode={mode}
          onSwitch={() => {
            dispatchMode({ type: 'switch' })
          }}
        />
      }
    >
      {mode.mode === 'chooser' && (
        <Chooser
          suggest={mode.suggest}
          onChoose={(to) => {
            dispatchMode({ type: 'choose', mode: to })
          }}
          onRemoved={onRemoved}
        />
      )}
      {mode.mode === 'firmware' && (
        <Installer
          state={installer}
          dispatch={dispatchInstaller}
          onLock={onLock}
          onTether={() => {
            setView('tether')
          }}
          onBackToWebcam={
            mode.fromWebcam
              ? () => {
                  dispatchMode({ type: 'switch' })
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
              dispatchMode({ type: 'home' })
            }}
            onFirmware={() => {
              // the firmware step at once when there is a card to write to; else the card step first
              dispatchMode({ type: 'firmwareForWebcam' })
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
    </PageFrame>
  )
}
