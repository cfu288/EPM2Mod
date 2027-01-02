import { useCallback, useEffect, useReducer, useRef } from 'react'
import { REPO } from '@epm2mod/ui'
import { api } from './api'
import { primary, secondary } from './parts'
import { alarming, autoCheck, initialSetup, line, problemParts, reduceSetup, resumed, screen, step } from './setupFlow'

const DOWNLOAD = `${REPO}/releases/latest`
/** The webcam guide: everything the screen does not say. */
export const HELP = `${REPO}/blob/main/docs/guide/webcam.md`
const STEPS = ['Connect the camera', 'Turn on the menu bar app', 'Allow the camera on this Mac']

const message = (error: unknown) =>
  error instanceof TypeError
    ? 'EPM2Mod is not running. Open it again from your Applications folder.'
    : error instanceof Error
      ? error.message
      : String(error)

/** The setup of the webcam and tethering: check the camera, turn on the menu bar app, allow the camera in macOS. */
export function WebcamSetup({
  onLock,
  onFirmware,
  onHome,
}: {
  onLock: (why: '' | 'closed') => void
  onFirmware: () => void
  onHome: () => void
}) {
  const [state, dispatch] = useReducer(reduceSetup, initialSetup)
  const view = screen(state)
  useEffect(() => {
    onLock(view === 'closed' ? 'closed' : '')
  }, [onLock, view])

  const pending = useRef(false)
  const generation = useRef(0)
  useEffect(() => {
    let active = true
    let polling = false
    const poll = () => {
      if (pending.current || polling) return
      polling = true
      const current = generation.current
      void Promise.allSettled([api.webcam(), api.device()]).then(([camera, device]) => {
        polling = false
        if (!active || current !== generation.current) return
        if (camera.status === 'fulfilled' && camera.value.check) {
          const { check, firmware, camera: connected } = camera.value
          dispatch({ type: 'server', check, firmware, camera: connected })
        }
        if (device.status === 'fulfilled') dispatch({ type: 'device', ...device.value })
      })
    }
    poll()
    const id = window.setInterval(poll, 1000)
    return () => {
      active = false
      window.clearInterval(id)
    }
  }, [])

  const send = useCallback((request: () => Promise<unknown>) => {
    if (pending.current) return
    pending.current = true
    generation.current += 1
    void request().finally(() => {
      pending.current = false
    })
  }, [])

  const check = useCallback(
    (auto = false) => {
      send(() => {
        dispatch({ type: 'check', auto })
        return api.webcamAction('check').catch((error: unknown) => {
          dispatch({ type: 'server', check: { status: 'error', error: message(error), problem: '' } })
        })
      })
    },
    [send],
  )
  // a camera that comes onto the bus is checked at once, so step 1 follows the cable
  const auto = autoCheck(state)
  useEffect(() => {
    if (auto) check(true)
  }, [auto, check])
  const turnDevice = () => {
    send(() => {
      dispatch({ type: 'deviceTurn' })
      return api.deviceAction('on').then(
        (d) => {
          dispatch({ type: 'device', ...d })
        },
        (error: unknown) => {
          dispatch({ type: 'deviceFailed', error: message(error) })
        },
      )
    })
  }
  const turnMenubar = () => {
    send(() => {
      dispatch({ type: 'menubarTurn' })
      return api.deviceAction('menubar-on').then(
        (d) => {
          dispatch({ type: 'device', ...d })
        },
        (error: unknown) => {
          dispatch({ type: 'menubarFailed', error: message(error) })
        },
      )
    })
  }

  const button = (label: string, onClick: () => void, disabled = false) => (
    <button type="button" className={primary} disabled={disabled} onClick={onClick}>
      {label}
    </button>
  )
  const now = step(view)

  if (view === 'closed')
    return (
      <section aria-labelledby="webcam-title" className="space-y-6">
        <Title text="EPM2Mod is closed" />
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

  return (
    <section aria-labelledby="webcam-title" className="space-y-5">
      <div className="flex items-baseline justify-between gap-3">
        <Title text={view === 'done' ? 'Webcam and tethering are set up' : 'Set up webcam and tethering'} />
        <a className="underline" href={HELP} target="_blank" rel="noreferrer">
          Help
        </a>
      </div>

      {now > 0 && (
        <ol aria-label="Setup steps" className="flex flex-col gap-1 text-sm sm:flex-row sm:gap-4">
          {STEPS.map((title, i) => (
            <li
              key={title}
              aria-current={i + 1 === now ? 'step' : undefined}
              className={i + 1 === now ? 'font-bold' : 'text-ink-soft'}
            >
              {i + 1 < now ? '✓' : `${String(i + 1)}.`} {title}
            </li>
          ))}
        </ol>
      )}

      {resumed(state) && <p>{resumed(state)}</p>}
      <p role="status" className={alarming(state) ? 'border-ink border-l-4 pl-3 font-bold' : 'font-bold'}>
        {line(state)}
      </p>
      {view === 'check-problem' && problemParts(state.check.error)[1] && <p>{problemParts(state.check.error)[1]}</p>}
      {view === 'done' && (
        <>
          <p>Before each use:</p>
          <ol aria-label="Before each use" className="list-decimal space-y-1 pl-5">
            <li>Turn the camera off and connect its USB cable to this Mac.</li>
            <li>Turn the camera on, select MTP on its USB screen, and press OK.</li>
            <li>
              For the webcam, select EPM2Mod E-PM2 in your video app. For tethering, select the camera icon in the menu
              bar, then Start Tethering.
            </li>
          </ol>
          <p className="text-ink-soft text-sm">
            If a video app is already open, quit and reopen it so EPM2Mod E-PM2 appears in its camera list. If an app
            lists EPM2Mod E-PM2 but shows no picture after 30 seconds, restart the Mac.
          </p>
        </>
      )}

      {['connect', 'checking', 'check-problem'].includes(view) && (
        <ol className="list-decimal space-y-1 pl-5">
          <li>Turn the camera off and connect its USB cable to this Mac.</li>
          <li>Turn the camera on.</li>
          <li>On the camera&apos;s USB screen, select MTP and press OK.</li>
          <li>
            If your Mac asks to let EPM2Mod Camera Helper access files on a removable volume, select Allow. EPM2Mod uses
            it to reach the camera over USB.
          </li>
        </ol>
      )}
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
      {view === 'menubar-approval' && (
        <p>
          Open System Settings, go to General &gt; Login Items, and turn on EPM2Mod Webcam. Then select Check again.
        </p>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
        {view === 'connect' &&
          button('Check the camera', () => {
            check()
          })}
        {view === 'checking' && button('Checking…', () => undefined, true)}
        {view === 'check-problem' &&
          button('Check again', () => {
            check()
          })}
        {view === 'firmware' && state.firmware.installer && button('Install the firmware first', onFirmware)}
        {view === 'firmware' && (
          <button
            type="button"
            className={secondary}
            onClick={() => {
              check()
            }}
          >
            Check again
          </button>
        )}
        {view === 'allow' && button('Allow the camera', turnDevice)}
        {view === 'update' && button('Update the webcam', turnDevice)}
        {view === 'menubar-stopped' && button('Start the menu bar app', turnMenubar)}
        {view === 'approve' && (
          <>
            {button('Open System Settings', () => {
              send(() => api.deviceAction('settings').catch(() => undefined))
            })}
            <button
              type="button"
              className={secondary}
              disabled={state.device.status === 'turning-on'}
              onClick={turnDevice}
            >
              Show the request again
            </button>
          </>
        )}
        {view === 'ext-problem' && button('Try again', turnDevice)}
        {view === 'menubar' &&
          button(
            state.menubar === 'turning-on' ? 'Turning on…' : 'Turn on the menu bar app',
            turnMenubar,
            state.menubar === 'turning-on',
          )}
        {view === 'menubar-approval' && button('Check again', turnMenubar)}
        {view === 'done' && button('Home', onHome)}
        {view === 'menubar-problem' && button('Try again', turnMenubar)}
        {alarming(state) && (
          <a className="underline" href={`${HELP}#if-something-is-wrong`} target="_blank" rel="noreferrer">
            More help with this
          </a>
        )}
      </div>
    </section>
  )
}

function Title({ text }: { text: string }) {
  return (
    <h1
      id="webcam-title"
      tabIndex={-1}
      className="font-display text-3xl font-extrabold tracking-tight focus:outline-none"
    >
      {text}
    </h1>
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

/** Eject the disk image, then open the app from Applications and come back to the setup. */
function OpenStep() {
  return (
    <>
      <li>If the Finder sidebar shows EPM2Mod with ⏏ next to it, select ⏏.</li>
      <li>
        Open Finder, select Applications, and open EPM2Mod. It opens in a new tab: use that one, and close this old tab.
        In the new tab, select Set up webcam and tethering.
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
