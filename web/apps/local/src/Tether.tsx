// The tether page: each photo the camera takes goes into a folder that the photographer's editor watches.
import { useCallback, useEffect, useId, useReducer, useRef, useState } from 'react'
import { ArrowPathIcon, CheckCircleIcon, ExclamationTriangleIcon } from '@heroicons/react/20/solid'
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
      if (nothingKept(run)) return 'Connected, but no files match your filter.'
      return "Connected. Shoot with the camera's shutter button or select Take a photo."
    case 'reconnecting':
      return 'Camera disconnected.'
    case 'stopped':
      return 'Stopped. Your photos are in the folder and you can unplug the camera.'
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
      <p className="font-bold">Connect the camera</p>
      <ol className="list-decimal pl-5">
        <li>Turn the camera off.</li>
        <li>Connect it to your Mac with its USB cable, then turn it back on.</li>
        <li>On the camera&apos;s USB screen, select MTP and press OK.</li>
      </ol>
    </div>
  )
}

/** Tethered shooting: one of the app's tools (mode.ts); a run goes on in the server while another tool shows. */
export function TetherPage() {
  const [state, dispatch] = useReducer(reduce, initial)
  const folderId = useId()
  const [busy, setBusy] = useState(false)
  const generation = useRef(0)
  const action = (request: () => Promise<unknown>) => {
    if (busy) return
    generation.current += 1
    setBusy(true)
    void request().finally(() => {
      setBusy(false)
    })
  }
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
    if (!live || busy) return
    const current = generation.current
    let polling = false
    const timer = window.setInterval(() => {
      if (polling) return
      polling = true
      api
        .tether()
        .then(
          (run) => {
            if (current !== generation.current) return
            dispatch({ type: 'polled', run })
          },
          (error: unknown) => {
            if (current === generation.current) fail(error)
          },
        )
        .finally(() => {
          polling = false
        })
    }, 1000)
    return () => {
      window.clearInterval(timer)
    }
  }, [live, busy, fail])

  const start = () => {
    action(() =>
      api.tetherStart(state.folder.trim(), state.keep).then((run) => {
        dispatch({ type: 'started', run })
      }, fail),
    )
  }
  const choose = () => {
    action(() =>
      api.chooseFolder().then(({ folder }) => {
        if (folder) dispatch({ type: 'folder', folder })
      }, fail),
    )
  }
  const run = state.run

  return (
    <main className="mx-auto max-w-3xl space-y-10 px-4 py-10">
      {state.problem && (
        <p
          role="alert"
          className="flex items-start gap-x-2 border-l-4 border-red-700 bg-red-50 py-2 pr-3 pl-3 text-sm text-red-800"
        >
          <ExclamationTriangleIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>{sentence(state.problem)}</span>
        </p>
      )}
      {state.phase === 'setup' ? (
        <Step
          title="Where should the photos go?"
          actions={
            <>
              {!canStart(state) && <p className="text-ink-soft self-center text-sm">Choose a folder to start.</p>}
              <button type="button" disabled={busy || !canStart(state)} onClick={start} className={primary}>
                Start
              </button>
            </>
          }
        >
          <p>
            Each photo you take is copied to a folder on your Mac using its card filename. Existing files are never
            overwritten.
          </p>
          <div className="space-y-2">
            <label htmlFor={folderId} className="block font-bold">
              Destination folder
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                id={folderId}
                value={state.folder}
                readOnly
                onClick={choose}
                aria-describedby={`${folderId}-hint`}
                placeholder="No folder chosen"
                className="border-ink w-full cursor-pointer border bg-white px-2 py-2"
              />
              <button type="button" disabled={busy} onClick={choose} className="btn shrink-0 justify-center px-4 py-2">
                Choose…
              </button>
            </div>
            <p id={`${folderId}-hint`} className="text-ink-soft text-sm">
              Pick a folder your photo editor watches to review each shot as it arrives.
            </p>
          </div>
          <fieldset className="space-y-3">
            <legend className="mb-2 font-bold">Files to copy</legend>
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
              Only these file types are copied to the folder. All photos stay on the camera&apos;s card.
            </p>
          </fieldset>
          <ConnectSteps />
        </Step>
      ) : (
        <Step
          title={live ? 'Shooting' : 'Stopped'}
          actions={
            live ? (
              <>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    action(() =>
                      api.tetherStop().then((next) => {
                        dispatch({ type: 'polled', run: next })
                      }, fail),
                    )
                  }}
                  className={`${secondary} sm:mr-auto`}
                >
                  Stop tethering
                </button>
                <button
                  type="button"
                  disabled={busy || !canShoot(state) || (run?.shots_waiting ?? 0) > 0 || nothingKept(run)}
                  onClick={() => {
                    action(() =>
                      api.tetherShoot().then((next) => {
                        dispatch({ type: 'polled', run: next })
                      }, fail),
                    )
                  }}
                  className={primary}
                >
                  {(run?.shots_waiting ?? 0) > 0 ? 'Taking a photo…' : 'Take a photo'}
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => {
                    dispatch({ type: 'settings' })
                  }}
                  className={`${secondary} sm:mr-auto`}
                >
                  Change settings
                </button>
                <button type="button" disabled={busy} onClick={start} className={primary}>
                  Start again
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
                  Reconnect the cable
                  {run.wait_left != null ? ` within ${clock(run.wait_left)}` : ''} to resume automatically.
                </li>
                <li>On the camera&apos;s USB screen, select MTP and press OK.</li>
              </ol>
              <p className="text-ink-soft text-sm">
                Photos already copied are in the folder. Any photos taken while disconnected will copy once you
                reconnect.
              </p>
            </div>
          )}
          {run?.status === 'failed' && (
            <ol className="list-decimal pl-5">
              <li>Connect the camera and select MTP on its USB screen.</li>
              <li>Select Start again.</li>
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
            <p role="alert" className="border-l-4 border-amber-600 bg-amber-50 py-2 pr-3 pl-3 text-sm text-amber-900">
              The camera is set to {run?.camera_saves === 'raw' ? 'RAW only' : 'JPEG only'}, so no{' '}
              {run?.only === 'raw' ? 'RAW' : 'JPEG'} files will be copied. Change MENU → Shooting Menu 1 → Image quality
              on the camera to {run?.only === 'raw' ? 'RAW' : 'a JPEG option'} or RAW+JPEG (this page updates within
              about 10 seconds), or select Stop tethering and then Change settings.
            </p>
          )}
          <dl className="space-y-1">
            <div>
              <dt className="inline font-bold">Folder: </dt>
              <dd className="inline break-all">{run?.folder ?? state.folder}</dd>{' '}
              <button
                type="button"
                onClick={() => {
                  action(() => api.openFolder().catch(fail))
                }}
                className="underline"
              >
                Open folder
              </button>
            </div>
            <div>
              <dt className="inline font-bold">Copying: </dt>
              <dd className="inline">{KEEP.find((k) => k.keep === (run?.only ?? state.keep))?.title}</dd>
            </div>
            <div>
              <dt className="sr-only">Photos</dt>
              <dd>
                {received(run)}
                {run?.last ? ` (latest: ${photoName(run.last)})` : ''}
              </dd>
            </div>
          </dl>
        </Step>
      )}
    </main>
  )
}
