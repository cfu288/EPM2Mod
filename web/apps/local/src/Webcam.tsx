import { useCallback, useEffect, useReducer, useRef, useState, useSyncExternalStore } from 'react'
import { Cog6ToothIcon } from '@heroicons/react/20/solid'
import { REPO } from '@epm2mod/ui'
import { api } from './api'
import { primary, secondary } from './parts'
import {
  alarming,
  AUTO_START,
  deviceBusy,
  deviceChecked,
  hasDevice,
  hint,
  initialWebcam,
  line,
  problemParts,
  reduceWebcam,
  running,
  screen,
  SETUP,
  type Screen,
  type WebcamState,
} from './webcamFlow'

const DOWNLOAD = `${REPO}/releases/latest`
/** The webcam guide: everything the screen does not say. */
export const HELP = `${REPO}/blob/main/docs/guide/webcam.md`
/** The user chose OBS only: kept on this Mac, so the screen does not ask again. */
const OBS_ONLY = 'epm2mod-webcam-obs-only'
const SIZES: { width: WebcamState['width']; label: string }[] = [
  { width: 1920, label: 'Full HD (1920 × 1080)' },
  { width: 1280, label: 'HD (1280 × 720)' },
  { width: 640, label: 'Small (640 × 360), if the picture stutters' },
]
/** The screens that show the picture. */
const PICTURE: Screen[] = ['live', 'photo', 'warm']

const message = (error: unknown) =>
  error instanceof TypeError
    ? 'EPM2Mod is not running. Open it again from your Applications folder.'
    : error instanceof Error
      ? error.message
      : String(error)

/** The Webcam screen: the picture, one line, one button, Settings and Help. */
export function Webcam({
  onLock,
  onFirmware,
}: {
  onLock: (why: '' | 'busy' | 'closed') => void
  onFirmware: () => void
}) {
  const [state, dispatch] = useReducer(reduceWebcam, initialWebcam, (s) => ({
    ...s,
    obsOnly: localStorage.getItem(OBS_ONLY) === '1',
  }))
  const live = running(state)
  const view = screen(state)
  // a running session stops only with Stop: the header's switch waits until it has stopped; a closed app has none
  const lock = view === 'closed' ? 'closed' : live || view === 'stopping' ? 'busy' : ''
  useEffect(() => {
    onLock(lock)
  }, [onLock, lock])

  const poll = useCallback(
    () =>
      Promise.allSettled([
        api.webcam().then(
          (s) => {
            dispatch({ type: 'server', ...s })
          },
          (error: unknown) => {
            dispatch({ type: 'failed', error: message(error) })
          },
        ),
        api.device().then(
          (d) => {
            dispatch({ type: 'device', ...d })
          },
          () => undefined, // an app without the camera for video apps: it stays unavailable
        ),
      ]),
    [],
  )
  // the first answers came: the screen knows whether the setup is done
  const [polled, setPolled] = useState(false)
  useEffect(() => {
    void poll().then(() => {
      setPolled(true)
    })
    const id = window.setInterval(poll, 1000)
    return () => {
      window.clearInterval(id)
    }
  }, [poll])

  // the webcam starts when the screen first shows a camera that is set up (on open, or when the setup is done), as
  // webcam apps show their picture on open; once per visit, so a Stop stays stopped
  const autoStart = useRef(true)
  const { width } = state
  useEffect(() => {
    if (!polled || !autoStart.current || !AUTO_START.includes(view)) return
    autoStart.current = false
    dispatch({ type: 'start' })
    api.webcamAction('start', width).catch((error: unknown) => {
      dispatch({ type: 'failed', error: message(error) })
    })
  }, [polled, view, width])

  const act = (action: 'start' | 'stop') => {
    autoStart.current = false
    dispatch({ type: action })
    api.webcamAction(action, state.width).catch((error: unknown) => {
      dispatch({ type: 'failed', error: message(error) })
    })
  }

  const turnDevice = (on: boolean) => {
    dispatch({ type: 'deviceTurn', on })
    api.deviceAction(on ? 'on' : 'off').then(
      (d) => {
        dispatch({ type: 'device', ...d })
      },
      (error: unknown) => {
        dispatch({ type: 'deviceFailed', error: message(error) })
      },
    )
  }

  const obsOnly = (on: boolean) => {
    if (on) localStorage.setItem(OBS_ONLY, '1')
    else localStorage.removeItem(OBS_ONLY)
    dispatch({ type: 'obsOnly', on })
  }

  if (view === 'closed')
    return (
      <section aria-labelledby="webcam-title" className="space-y-6">
        <h1
          id="webcam-title"
          tabIndex={-1}
          className="font-display text-3xl font-extrabold tracking-tight focus:outline-none"
        >
          EPM2Mod is closed
        </h1>
        <p role="status">{line(state)}</p>
        <ol className="list-decimal space-y-3 pl-5">
          {state.closed === 'replace' && <DragStep replace />}
          {state.closed === 'move' && (
            <li>
              If EPM2Mod is not in your Applications folder yet: in Finder, open Downloads, double-click the newest
              EPM2Mod file and drag the EPM2Mod icon onto the Applications folder.
            </li>
          )}
          <OpenStep />
        </ol>
      </section>
    )

  const setup = SETUP.includes(view)
  const button = (label: string, onClick: () => void, disabled = false) => (
    <button type="button" className={primary} disabled={disabled} onClick={onClick}>
      {label}
    </button>
  )
  return (
    <section aria-labelledby="webcam-title" className="space-y-5">
      <div className="flex items-baseline justify-between gap-3">
        <h1
          id="webcam-title"
          tabIndex={-1}
          className="font-display text-3xl font-extrabold tracking-tight focus:outline-none"
        >
          Webcam
        </h1>
        <a className="underline" href={HELP} target="_blank" rel="noreferrer">
          Help
        </a>
      </div>

      {PICTURE.includes(view) && (
        <img
          src="/webcam/stream.mjpg?preview"
          alt="What the camera sees"
          className="border-ink aspect-video w-full max-w-xl border bg-black object-contain"
        />
      )}

      <p role="status" className={alarming(state) ? 'border-ink border-l-4 pl-3 font-bold' : 'font-bold'}>
        {line(state)}
      </p>
      {hint(state) && <p className="text-ink-soft text-sm">{hint(state)}</p>}
      {view === 'problem' && problemParts(state.error)[1] && <p>{problemParts(state.error)[1]}</p>}

      {view === 'move' && (
        <ol className="list-decimal space-y-2 pl-5">
          <MoveSteps
            onClose={() => {
              dispatch({ type: 'closed', kind: 'move' })
            }}
          />
        </ol>
      )}
      {view === 'new-copy' && (
        <ol className="list-decimal space-y-2 pl-5">
          <MoveSteps
            replace
            onClose={() => {
              dispatch({ type: 'closed', kind: 'replace' })
            }}
          />
        </ol>
      )}
      {view === 'approve' && <ApproveSteps macos={state.device.macos} />}

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        {view === 'firmware' && state.firmware.installer && button('Install the webcam firmware', onFirmware)}
        {view === 'turn-on' && (
          <>
            {button('Add to video apps', () => {
              turnDevice(true)
            })}
            <button
              type="button"
              className={secondary}
              onClick={() => {
                obsOnly(true)
              }}
            >
              Use the stream address only
            </button>
          </>
        )}
        {view === 'approve' && (
          <>
            {button('Open System Settings', () => {
              api.deviceAction('settings').catch(() => undefined)
            })}
            <button
              type="button"
              className={secondary}
              disabled={state.device.status === 'turning-on'}
              onClick={() => {
                turnDevice(true)
              }}
            >
              Show the request again
            </button>
          </>
        )}
        {view === 'ext-problem' &&
          button('Try again', () => {
            turnDevice(true)
          })}
        {['ready', 'stopped'].includes(view) &&
          button('Start', () => {
            act('start')
          })}
        {view === 'problem' &&
          button('Try again', () => {
            act('start')
          })}
        {(live || view === 'stopping') &&
          button(
            'Stop',
            () => {
              act('stop')
            },
            view === 'stopping',
          )}
        {alarming(state) && (
          <a className="underline" href={`${HELP}#if-something-is-wrong`} target="_blank" rel="noreferrer">
            More help with this
          </a>
        )}
      </div>

      {!setup && view !== 'unavailable' && (
        <Settings
          state={state}
          onWidth={(width) => {
            dispatch({ type: 'width', width })
            api.webcamAction('size', width).catch(() => undefined)
          }}
          onCalls={(on) => {
            if (on) obsOnly(false)
            turnDevice(on)
          }}
        />
      )}
    </section>
  )
}

/** Where macOS asks for the approval, by its version. */
function ApproveSteps({ macos }: { macos: number }) {
  return (
    <ol className="list-decimal space-y-1 pl-5">
      <li>Select Open System Settings.</li>
      {macos >= 15 ? (
        <>
          <li>Under Login Items &amp; Extensions, select ⓘ on the Camera Extensions line.</li>
          <li>Turn on EPM2Mod, give your password or Touch ID if asked, then select Done.</li>
        </>
      ) : (
        <>
          <li>Under Security, next to “System software from application EPM2Mod was blocked”, select Allow.</li>
          <li>Give your password or Touch ID if asked.</li>
        </>
      )}
      <li>Come back here: this screen moves on by itself.</li>
    </ol>
  )
}

/** The settings not needed every day: size, the stream's address, the camera in video apps. */
function Settings({
  state,
  onWidth,
  onCalls,
}: {
  state: WebcamState
  onWidth: (width: WebcamState['width']) => void
  onCalls: (on: boolean) => void
}) {
  const live = running(state)
  const checked = deviceChecked(state)
  return (
    <details className="border-rule border p-4">
      <summary className="flex cursor-pointer items-center gap-x-2 font-bold">
        <Cog6ToothIcon aria-hidden="true" className="size-5" />
        Settings
      </summary>
      <div className="mt-4 space-y-5">
        <fieldset disabled={live} className="space-y-2">
          <legend className="font-bold">Picture size</legend>
          {SIZES.map((size) => (
            <label key={size.width} className="flex items-center gap-x-2">
              <input
                type="radio"
                name="size"
                checked={state.width === size.width}
                onChange={() => {
                  onWidth(size.width)
                }}
              />
              {size.label}
            </label>
          ))}
          {live && <p className="text-ink-soft text-sm">Stop to change the size.</p>}
        </fieldset>

        {hasDevice(state) && state.device.status !== 'move' && (
          <div className="space-y-2">
            <label className="flex items-center gap-x-3 font-bold">
              <input
                type="checkbox"
                role="switch"
                className="h-5 w-5"
                checked={checked}
                aria-checked={checked}
                disabled={deviceBusy(state) || (live && state.device.status === 'on')}
                onChange={() => {
                  onCalls(!checked)
                }}
              />
              Use in video apps
            </label>
            {live && state.device.status === 'on' && (
              <p className="text-ink-soft text-sm">Stop to remove the camera from video apps.</p>
            )}
            {state.device.removed && state.device.status === 'off' && (
              <p className="text-sm">Removed. Quit your video app and open it again to update its camera list.</p>
            )}
          </div>
        )}

        <div className="space-y-2">
          <p className="font-bold">Streaming apps</p>
          <p className="text-sm">In a streaming app, add this address as a media source:</p>
          <Address label="Stream address" value={`${state.address}/stream.mjpg`} />
          <p className="text-sm">If the picture stays black, add this address as a browser source instead:</p>
          <Address label="Browser address" value={`${state.address}/`} />
        </div>
      </div>
    </details>
  )
}

/** Drag the downloaded app onto Applications; `replace`: over the old copy. */
function DragStep({ replace = false }: { replace?: boolean }) {
  return replace ? (
    <>
      <li>In Finder, open Downloads and drag every EPM2Mod file to the Trash.</li>
      <li>
        <a className="underline" href={DOWNLOAD} target="_blank" rel="noreferrer">
          Download EPM2Mod again
        </a>{' '}
        (on that page, under Assets, select the file whose name ends in .dmg).
      </li>
      <li>When the download is done, double-click EPM2Mod in Downloads.</li>
      <li>Drag the EPM2Mod icon onto the Applications folder. If your Mac asks, select Replace.</li>
    </>
  ) : (
    <li>
      In Finder, open Downloads and double-click the newest EPM2Mod file (the one with the latest date). Drag the
      EPM2Mod icon onto the Applications folder. If your Mac asks, select Replace.
    </li>
  )
}

/** Eject the disk image, then open the app from Applications and come back to the switch. */
function OpenStep() {
  return (
    <>
      <li>If the Finder sidebar shows EPM2Mod with ⏏ next to it, select ⏏.</li>
      <li>
        Open Finder, select Applications, and open EPM2Mod. It opens in a new tab: use that one, and close this old tab.
        In the new tab, select Use as a webcam, then Add to video apps.
      </li>
    </>
  )
}

/** Open the copy in Applications instead of this one; `replace`: a new download replaces the running copy, so close it
 * first. Closing shows the steps that are left. */
function MoveSteps({ replace = false, onClose }: { replace?: boolean; onClose: () => void }) {
  const close = (
    <li key="close" className="space-y-2">
      <p>{replace ? 'Close EPM2Mod:' : 'Close the EPM2Mod you opened from the download:'}</p>
      <button
        type="button"
        className="btn px-3 py-1 text-sm"
        onClick={() => {
          api.quit().catch(() => undefined)
          onClose()
        }}
      >
        Close EPM2Mod
      </button>
    </li>
  )
  return replace ? (
    <>
      {close}
      <DragStep replace />
      <OpenStep />
    </>
  ) : (
    <>
      <DragStep />
      {close}
      <OpenStep />
    </>
  )
}

// The address copied last: only its button says Copied, for 2 seconds.
let copiedValue = ''
let copiedTimer = 0
const copiedListeners = new Set<() => void>()
function setCopied(value: string) {
  copiedValue = value
  copiedListeners.forEach((listener) => {
    listener()
  })
}
function subscribeCopied(listener: () => void) {
  copiedListeners.add(listener)
  return () => {
    copiedListeners.delete(listener)
  }
}

/** An address for OBS, with a button that copies it; the button says Copied for 2 seconds. */
function Address({ label, value }: { label: string; value: string }) {
  const copied = useSyncExternalStore(subscribeCopied, () => copiedValue === value)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm font-bold">{label}:</span>
      <code className="border-ink border px-2 py-1 text-sm break-all">{value}</code>
      <button
        type="button"
        className="btn px-3 py-1 text-sm"
        onClick={() => {
          navigator.clipboard.writeText(value).then(
            () => {
              setCopied(value)
              window.clearTimeout(copiedTimer)
              copiedTimer = window.setTimeout(() => {
                setCopied('')
              }, 2000)
            },
            () => undefined,
          )
        }}
      >
        {copied ? 'Copied' : 'Copy'}
      </button>
    </div>
  )
}
