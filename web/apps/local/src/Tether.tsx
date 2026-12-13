// The tether page: each photo the camera takes goes into a folder that the photographer's editor watches.
import { useCallback, useEffect, useId, useReducer, useRef } from 'react'
import { ArrowPathIcon, CheckCircleIcon, ExclamationTriangleIcon } from '@heroicons/react/20/solid'
import { PageFrame } from '@epm2mod/ui'
import { api, type Keep, type TetherState } from './api'
import { Choice, primary, secondary, Step } from './parts'
import { canShoot, canStart, initial, reduce, running } from './tetherFlow'

const message = (error: unknown) => (error instanceof Error ? error.message : String(error))

const KEEP: { keep: Keep; title: string }[] = [
  { keep: 'both', title: 'JPEG and RAW' },
  { keep: 'jpeg', title: 'JPEG only' },
  { keep: 'raw', title: 'RAW only' },
]

/** One line for the run's status. */
function statusLine(run: TetherState | null): string {
  switch (run?.status) {
    case 'waiting':
      return 'Waiting for the camera.'
    case 'connected':
      if (nothingKept(run)) return 'Connected to the camera, but nothing will reach the folder.'
      return "Connected to the camera. Take photos with the camera's shutter button or with Take a photo."
    case 'reconnecting':
      return 'The camera is disconnected.'
    case 'stopped':
      return 'Stopped. The photos received are in the folder. You can unplug the camera.'
    case 'failed':
      return sentence(run.error ?? 'the camera stopped answering, so tethering stopped')
    default:
      return ''
  }
}

/** A message from the server as a sentence: a capital first letter and a final period. */
const sentence = (text: string) => {
  const trimmed = text.trim()
  return `${trimmed.charAt(0).toUpperCase()}${trimmed.slice(1)}${/[.!?]$/.test(trimmed) ? '' : '.'}`
}

const count = (n: number, one: string, many: string) => `${String(n)} ${n === 1 ? one : many}`
/** The photos and, when a photo has more than one file (JPEG and RAW), the files. */
const received = (run: TetherState | null) => {
  const photos = run?.photos ?? 0
  const files = run?.files ?? 0
  const both = files > photos ? ` (${count(files, 'file', 'files')})` : ''
  return `${count(photos, 'photo', 'photos')} received${both}`
}
/** The photo's name without folder and suffix: its JPEG and RAW share it. */
const photoName = (path: string) => (path.split(/[\\/]/).pop() ?? path).replace(/\.[^.]*$/, '')

/** The status's color: green connected, amber waiting or disconnected, red stopped by a failure. */
const tone = (run: TetherState | null) =>
  run?.status === 'connected' && !nothingKept(run)
    ? 'border-green-700 text-green-800'
    : run?.status === 'failed'
      ? 'border-red-700 text-red-800'
      : run?.status === 'stopped'
        ? 'border-ink'
        : 'border-amber-600 text-amber-800'

function StatusIcon({ run }: { run: TetherState | null }) {
  const icon = 'mt-1 size-5 shrink-0'
  if (run?.status === 'connected' && !nothingKept(run)) return <CheckCircleIcon aria-hidden="true" className={icon} />
  if (run?.status === 'failed' || run?.status === 'reconnecting' || nothingKept(run))
    return <ExclamationTriangleIcon aria-hidden="true" className={icon} />
  if (run?.status === 'waiting') return <ArrowPathIcon aria-hidden="true" className={`${icon} animate-spin`} />
  return null
}

/** The camera saves only a file type that Files to keep leaves out. */
const nothingKept = (run: TetherState | null) =>
  run?.camera_saves != null && run.camera_saves !== 'both' && run.only !== 'both' && run.camera_saves !== run.only

/** Seconds as minutes and seconds. */
const clock = (seconds: number) => `${String(Math.floor(seconds / 60))} min ${String(seconds % 60)} s`

/** How to connect the camera: on the setup screen, and while the page waits for the camera. */
function ConnectSteps() {
  return (
    <div className="space-y-1 text-sm">
      <p className="font-bold">Connect the camera, if it is not connected yet</p>
      <ol className="list-decimal pl-5">
        <li>Switch the camera off.</li>
        <li>Plug it into this computer with its USB cable. The camera switches on.</li>
        <li>If the camera shows a USB screen, choose MTP.</li>
      </ol>
    </div>
  )
}

export function TetherPage({ onBack }: { onBack: () => void }) {
  const [state, dispatch] = useReducer(reduce, initial)
  const folderId = useId()
  const folderRef = useRef<HTMLInputElement>(null)
  // after Use another folder, the empty folder field has the focus
  useEffect(() => {
    if (state.phase === 'setup' && state.newSession) folderRef.current?.focus()
  }, [state.phase, state.newSession])
  const fail = useCallback((error: unknown) => {
    dispatch({ type: 'problem', problem: message(error) })
  }, [])

  useEffect(() => {
    api.tether().then((run) => {
      dispatch({ type: 'loaded', run })
    }, fail)
  }, [fail])

  const live = state.phase === 'running' && running(state.run)
  useEffect(() => {
    if (!live) return
    const timer = window.setInterval(() => {
      api.tether().then((run) => {
        dispatch({ type: 'polled', run })
      }, fail)
    }, 1000)
    return () => {
      window.clearInterval(timer)
    }
  }, [live, fail])

  const start = () => {
    api.tetherStart(state.folder.trim(), state.keep).then((run) => {
      dispatch({ type: 'started', run })
    }, fail)
  }
  const choose = () => {
    api.chooseFolder().then(({ folder }) => {
      if (folder) dispatch({ type: 'folder', folder })
    }, fail)
  }
  const run = state.run

  return (
    <PageFrame subtitle="Installer">
      <main className="mx-auto max-w-3xl space-y-10 px-4 py-10">
        {state.problem && (
          <p role="alert" className="border-ink border-l-4 pl-3 text-sm">
            {state.problem}
          </p>
        )}
        {state.run === null && state.unavailable ? (
          <Step
            title="Tethered shooting"
            actions={
              <button type="button" onClick={onBack} className={secondary}>
                Back to the installer
              </button>
            }
          >
            <p>Tethered shooting works on macOS only.</p>
          </Step>
        ) : state.phase === 'setup' ? (
          <Step
            title="Tethered shooting"
            actions={
              <>
                <button type="button" onClick={onBack} className={`${secondary} sm:mr-auto`}>
                  Back to the installer
                </button>
                {!canStart(state) && <p className="text-ink-soft self-center text-sm">Choose a folder to start.</p>}
                <button type="button" disabled={!canStart(state)} onClick={start} className={primary}>
                  Start
                </button>
              </>
            }
          >
            <p>
              Each photo you take goes into a folder on this computer, under the name it has on the card. If a file with
              that name is already there, the new one is saved as P1010001-2.
            </p>
            <div className="space-y-2">
              <label htmlFor={folderId} className="block font-bold">
                Folder for the photos
              </label>
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  id={folderId}
                  value={state.folder}
                  onChange={(event) => {
                    dispatch({ type: 'folder', folder: event.target.value })
                  }}
                  aria-describedby={`${folderId}-hint`}
                  ref={folderRef}
                  placeholder="Choose the folder your editor watches"
                  className="border-ink w-full border bg-white px-2 py-2"
                />
                <button type="button" onClick={choose} className="btn shrink-0 justify-center px-4 py-2">
                  Choose…
                </button>
              </div>
              {state.newSession && state.lastFolder && (
                <p className="text-sm">
                  Last folder: <span className="break-all">{state.lastFolder}</span>{' '}
                  <button
                    type="button"
                    onClick={() => {
                      dispatch({ type: 'folder', folder: state.lastFolder })
                    }}
                    className="underline"
                  >
                    Use it again
                  </button>
                </p>
              )}
              <div id={`${folderId}-hint`} className="text-ink-soft space-y-1 text-sm">
                <p>To see each photo in your editor as it arrives, choose the folder it watches:</p>
                <ul className="list-disc pl-5">
                  <li>Capture One: the Capture folder of your session.</li>
                  <li>Lightroom Classic: an empty folder, set in File → Auto Import → Auto Import Settings.</li>
                </ul>
              </div>
            </div>
            <fieldset className="space-y-3">
              <legend className="mb-2 font-bold">Files to keep</legend>
              {KEEP.map(({ keep, title }) => (
                <Choice
                  key={keep}
                  group="keep"
                  title={title}
                  checked={state.keep === keep}
                  onChoose={() => {
                    dispatch({ type: 'keep', keep })
                  }}
                />
              ))}
              <p className="text-ink-soft text-sm">
                Only these file types are copied to the folder. The camera's picture quality setting decides which files
                it makes.
              </p>
            </fieldset>
            <ConnectSteps />
          </Step>
        ) : (
          <Step
            title="Tethered shooting"
            actions={
              live ? (
                <>
                  <button
                    type="button"
                    onClick={() => {
                      api.tetherStop().then((next) => {
                        dispatch({ type: 'polled', run: next })
                      }, fail)
                    }}
                    className={`${secondary} sm:mr-auto`}
                  >
                    Stop tethering
                  </button>
                  <button
                    type="button"
                    disabled={!canShoot(state) || (run?.shots_waiting ?? 0) > 0 || nothingKept(run)}
                    onClick={() => {
                      api.tetherShoot().then((next) => {
                        dispatch({ type: 'polled', run: next })
                      }, fail)
                    }}
                    className={primary}
                  >
                    {(run?.shots_waiting ?? 0) > 0 ? 'Taking a photo…' : 'Take a photo'}
                  </button>
                </>
              ) : (
                <>
                  <button type="button" onClick={onBack} className={`${secondary} sm:mr-auto`}>
                    Back to the installer
                  </button>
                  <button type="button" onClick={start} className={primary}>
                    Start again in this folder
                  </button>
                </>
              )
            }
          >
            <p role="status" className={`flex items-start gap-x-2 border-l-4 py-2 pl-3 text-lg font-bold ${tone(run)}`}>
              <StatusIcon run={run} />
              {statusLine(run)}
            </p>
            {run?.status === 'reconnecting' && (
              <div className="space-y-1">
                <ol className="list-decimal pl-5">
                  <li>
                    Plug the cable back in
                    {run.wait_left != null ? ` within ${clock(run.wait_left)}` : ''}. Tethering carries on by itself;
                    after that time it stops.
                  </li>
                  <li>If the camera shows a USB screen, choose MTP.</li>
                </ol>
                <p className="text-ink-soft text-sm">
                  The photos so far are in the folder. Photos taken while the cable is out are saved on the
                  camera&apos;s card.
                </p>
              </div>
            )}
            {run?.status === 'failed' && (
              <ol className="list-decimal pl-5">
                <li>Plug the camera in. If it shows a USB screen, choose MTP.</li>
                <li>Press Start again in this folder.</li>
              </ol>
            )}
            {run?.status === 'waiting' && run.error && (
              <details className="text-ink-soft text-sm">
                <summary className="cursor-pointer">Camera not found?</summary>
                {run.error}
              </details>
            )}
            {run?.status === 'waiting' && <ConnectSteps />}
            {nothingKept(run) && (
              <p role="alert">
                The camera saves {run?.camera_saves === 'raw' ? 'RAW only' : 'JPEG only'}, and you keep{' '}
                {run?.only === 'raw' ? 'RAW only' : 'JPEG only'}. On the camera, set MENU → Shooting Menu 1 → image
                quality to {run?.only === 'raw' ? 'RAW' : 'a JPEG option'} or a RAW+JPEG option, ; this page notices the
                change within about 10 seconds. Or press Stop tethering, then Change settings.
              </p>
            )}
            <dl className="space-y-1">
              <div>
                <dt className="inline font-bold">Folder: </dt>
                <dd className="inline break-all">{run?.folder ?? state.folder}</dd>{' '}
                <button
                  type="button"
                  onClick={() => {
                    api.openFolder().catch(fail)
                  }}
                  className="underline"
                >
                  Open the folder
                </button>
                {!live && (
                  <>
                    {' · '}
                    <button
                      type="button"
                      onClick={() => {
                        dispatch({ type: 'again' })
                      }}
                      className="underline"
                    >
                      Use another folder
                    </button>
                  </>
                )}
              </div>
              <div>
                <dt className="inline font-bold">Keeping: </dt>
                <dd className="inline">{KEEP.find((k) => k.keep === (run?.only ?? state.keep))?.title}</dd>
                {!live && (
                  <>
                    {' '}
                    <button
                      type="button"
                      onClick={() => {
                        dispatch({ type: 'settings' })
                      }}
                      className="underline"
                    >
                      Change settings
                    </button>
                  </>
                )}
              </div>
              {run?.camera_saves && (
                <div>
                  <dt className="inline font-bold">The camera saves: </dt>
                  <dd className="inline">{KEEP.find((k) => k.keep === run.camera_saves)?.title}</dd>
                </div>
              )}
              <div>
                <dt className="sr-only">Photos</dt>
                <dd>
                  {received(run)}
                  {run?.last ? `, the last one ${photoName(run.last)}` : ''}
                </dd>
              </div>
              {(run?.skipped ?? 0) > 0 && run?.last_skipped && (
                <div>
                  <dt className="sr-only">Not kept</dt>
                  <dd className="text-ink-soft">
                    The {/\.ORF$/i.test(run.last_skipped) ? 'RAW' : 'JPEG'} files stay on the camera&apos;s card: you
                    chose {KEEP.find((k) => k.keep === run.only)?.title ?? ''}.
                  </dd>
                </div>
              )}
            </dl>
          </Step>
        )}
      </main>
    </PageFrame>
  )
}
