import { useCallback, useEffect, useReducer, useState } from 'react'
import { REPO } from '@epm2mod/ui'
import { api } from './api'
import {
  alarming,
  detail,
  deviceBusy,
  deviceChecked,
  deviceSentence,
  hasDevice,
  initialWebcam,
  needsNewCopy,
  reduceWebcam,
  running,
  sentence,
  stepOneLead,
  type WebcamState,
} from './webcam'

const DOWNLOAD = `${REPO}/releases/latest`
const primary =
  'btn bg-ink hover:text-ink disabled:bg-rule justify-center px-6 py-3 text-base text-white hover:bg-white'
const secondary = 'btn justify-center px-6 py-3 text-base'
const SIZES: { width: WebcamState['width']; label: string }[] = [
  { width: 1920, label: 'Full HD (1920 × 1080), recommended' },
  { width: 1280, label: 'HD (1280 × 720)' },
  { width: 640, label: 'Small (640 × 360), if the picture stutters' },
]

/** The Webcam screen: start and stop the camera as a webcam, see it, and copy its address into OBS. */
export function Webcam({ onBack, onFirmware }: { onBack: () => void; onFirmware: () => void }) {
  const [state, dispatch] = useReducer(reduceWebcam, initialWebcam)
  const live = running(state)

  const poll = useCallback(() => {
    api.webcam().then(
      (s) => {
        dispatch({
          type: 'server',
          status: s.status,
          error: s.error,
          fps: s.fps,
          viewers: s.viewers,
          calls: s.calls,
          address: s.address,
          problem: s.problem,
          firmware: s.firmware,
          warning: s.warning,
        })
      },
      (error: unknown) => {
        dispatch({ type: 'failed', error: error instanceof Error ? error.message : String(error) })
      },
    )
    api.device().then(
      (d) => {
        dispatch({ type: 'device', ...d })
      },
      () => undefined, // an app without the switch: it stays unavailable
    )
  }, [])
  useEffect(() => {
    poll()
    const id = window.setInterval(poll, 1000)
    return () => {
      window.clearInterval(id)
    }
  }, [poll])

  const act = (action: 'start' | 'stop') => {
    dispatch({ type: action })
    api.webcamAction(action, state.width).catch((error: unknown) => {
      dispatch({ type: 'failed', error: error instanceof Error ? error.message : String(error) })
    })
  }

  const turnDevice = (on: boolean) => {
    dispatch({ type: 'deviceTurn', on })
    api.deviceAction(on ? 'on' : 'off').then(
      (d) => {
        dispatch({ type: 'device', ...d })
      },
      (error: unknown) => {
        dispatch({ type: 'deviceFailed', error: error instanceof Error ? error.message : String(error) })
      },
    )
  }

  const unavailable = state.status === 'unavailable'
  // Until the app is in Applications, the steps after step 1 happen in its new tab.
  const moving = state.device.status === 'move'
  const stepOneOpen = ['turning-on', 'waiting'].includes(state.device.status)
  if (state.closed)
    return (
      <section aria-labelledby="webcam-title" className="space-y-6">
        <h1 id="webcam-title" className="font-display text-3xl font-extrabold tracking-tight">
          EPM2Mod is closed
        </h1>
        <p role="status">
          {state.closed === 'move'
            ? 'Next: finish moving EPM2Mod with the steps below.'
            : 'Next: get a new copy with the steps below.'}
        </p>
        <ol className="list-decimal space-y-4 pl-5">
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
    <section aria-labelledby="webcam-title" className="space-y-6">
      <h1 id="webcam-title" className="font-display text-3xl font-extrabold tracking-tight">
        Use the camera as a webcam
      </h1>
      <p role="status" className={alarming(state) ? 'border-ink border-l-4 pl-3 font-bold' : ''}>
        {sentence(state)}
      </p>
      {state.status === 'streaming' && state.device.status === 'on' && state.calls === 0 && <CallApps />}
      {detail(state) && <p className={hasDevice(state) ? '' : 'text-sm'}>{detail(state)}</p>}
      {state.status === 'error' && state.problem === 'firmware' && state.firmware.installer && (
        <button type="button" onClick={onFirmware} className={primary}>
          Write the webcam firmware to the card
        </button>
      )}

      {state.status === 'streaming' && (
        <img
          src="/webcam/stream.mjpg?preview"
          alt="What the camera sees"
          className="border-ink aspect-video w-full max-w-md border bg-black object-contain"
        />
      )}

      {!unavailable && state.problem !== 'firmware' && !live && state.firmware.need && (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          <li>
            The webcam needs EPM2Mod {state.firmware.need} or a later webcam firmware on the camera. To check, on the
            camera: MENU, Setup Menu, Firmware.
          </li>
          <li>
            The camera does not charge over USB. For a long call, start with a full battery. During the stream the
            camera&apos;s screen stays dark to save the battery.
          </li>
        </ul>
      )}

      {!unavailable && state.problem !== 'firmware' && (
        <ol className="list-decimal space-y-4 pl-5">
          {hasDevice(state) && (
            <li className="space-y-3">
              <p>{stepOneLead(state)}</p>
              <CallCamera
                state={state}
                onTurn={turnDevice}
                onClosed={(kind) => {
                  dispatch({ type: 'closed', kind })
                }}
              />
            </li>
          )}
          {!moving && (
            <>
              <li className="space-y-2">
                <p>{plugStep(state.status)}</p>
                {!live && (
                  <p className="text-sm">
                    If the USB screen does not appear, set USB Mode to Auto on the camera: MENU, Custom Menu, tab U, USB
                    Mode, Auto. If the menu has no Custom Menu, first turn it on: MENU, Setup Menu, Menu Display, Custom
                    Menu Display, On. If you chose Storage by mistake, unplug the cable and plug it in again with the
                    camera off.
                  </p>
                )}
              </li>
              <li className="space-y-3">
                <p>{live ? 'The picture size, while it runs:' : 'Choose a picture size and select Start.'}</p>
                <fieldset disabled={live} className="space-y-2">
                  <legend className="sr-only">Picture size</legend>
                  {SIZES.map((size) => (
                    <label key={size.width} className="flex items-center gap-x-2">
                      <input
                        type="radio"
                        name="size"
                        checked={state.width === size.width}
                        onChange={() => {
                          dispatch({ type: 'width', width: size.width })
                        }}
                      />
                      {size.label}
                    </label>
                  ))}
                </fieldset>
                {!live &&
                  hasDevice(state) &&
                  state.device.status !== 'on' &&
                  !state.device.removed &&
                  !needsNewCopy(state) && (
                    <p>
                      {stepOneOpen
                        ? 'Zoom, Meet and FaceTime show the picture once step 1 shows On.'
                        : 'For Zoom, Meet or FaceTime, also check the box in step 1.'}
                    </p>
                  )}
                {live ? (
                  <button
                    type="button"
                    className={primary}
                    onClick={() => {
                      act('stop')
                    }}
                  >
                    Stop
                  </button>
                ) : (
                  <button
                    type="button"
                    className={primary}
                    disabled={state.status === 'stopping'}
                    onClick={() => {
                      act('start')
                    }}
                  >
                    Start
                  </button>
                )}
                {live && (
                  <p className="text-ink-soft text-sm">
                    {hasDevice(state)
                      ? 'To change the size or go back, select Stop first. Stop ends the picture in the call until you select Start again.'
                      : 'To change the size or go back, select Stop first. Stop ends the picture in OBS and in the call until you select Start again.'}
                  </p>
                )}
              </li>
            </>
          )}
          {hasDevice(state) ? null : state.status === 'streaming' && state.viewers > 0 ? (
            <li>OBS shows the picture.</li>
          ) : state.obsSeen ? (
            <li>OBS is set up: it keeps its setup, and shows the picture again after Start.</li>
          ) : (
            <li className="space-y-3">
              <ObsSteps state={state} />
            </li>
          )}
          {!hasDevice(state) && (
            <li className="space-y-2">
              <p>Use the picture in Zoom or Meet:</p>
              <ol className="list-[lower-alpha] space-y-2 pl-5">
                <li>In OBS, find the box named Controls at the bottom right and select Start Virtual Camera.</li>
                <li>
                  The first time, OBS shows how to allow its virtual camera in System Settings: follow those steps, then
                  select Start Virtual Camera again.
                </li>
                <li>
                  In the call, choose OBS Virtual Camera as the camera: in Zoom, the arrow next to Start Video; in Meet,
                  Settings, then Video; in FaceTime, the Video menu. If it is not in the list, quit the call app and
                  open it again.
                </li>
              </ol>
            </li>
          )}
        </ol>
      )}

      {hasDevice(state) && !moving && state.problem !== 'firmware' && (
        <details className="space-y-3">
          <summary className="cursor-pointer underline">For OBS Studio</summary>
          {state.status === 'streaming' && state.viewers > 0 ? (
            <p>OBS shows the picture.</p>
          ) : state.obsSeen ? (
            <p>OBS is set up: it keeps its setup, and shows the picture again after Start.</p>
          ) : (
            <ObsSteps state={state} />
          )}
        </details>
      )}

      {state.problem !== 'firmware' && (
        <div>
          <button type="button" onClick={onBack} disabled={live} className={secondary}>
            Back to the installer
          </button>
          {live && <p className="mt-2">Select Stop first to go back.</p>}
        </div>
      )}
    </section>
  )
}

/** The switch of the camera EPM2Mod E-PM2 for calls, its state, and the approval step it needs once. */
function CallCamera({
  state,
  onTurn,
  onClosed,
}: {
  state: WebcamState
  onTurn: (on: boolean) => void
  onClosed: (kind: 'move' | 'replace') => void
}) {
  const device = state.device
  const checked = deviceChecked(state)
  return (
    <div className="space-y-3">
      {device.status !== 'move' && !needsNewCopy(state) && (
        <label className="flex items-center gap-x-3 font-bold">
          <input
            type="checkbox"
            role="switch"
            className="h-5 w-5"
            checked={checked}
            aria-checked={checked}
            disabled={deviceBusy(state) || (running(state) && device.status === 'on')}
            onChange={() => {
              onTurn(!checked)
            }}
          />
          Use in Zoom, Meet and FaceTime
        </label>
      )}
      {deviceSentence(state) && (
        <p className={device.status === 'error' || device.status === 'move' ? 'border-ink border-l-4 pl-3' : ''}>
          {deviceSentence(state)}
        </p>
      )}
      {device.status === 'on' && !running(state) && (
        <ul className="list-disc space-y-1 pl-5">
          <li>Zoom: select Zoom &gt; Quit Zoom, then open Zoom again.</li>
          <li>FaceTime: select FaceTime &gt; Quit FaceTime, then open FaceTime again.</li>
          <li>Meet: reload its tab.</li>
          <li>After Start in step 3, choose EPM2Mod E-PM2 in your call.</li>
        </ul>
      )}
      {device.status === 'move' && (
        <ol className="list-[lower-alpha] space-y-2 pl-5">
          <MoveSteps
            onClose={() => {
              onClosed('move')
            }}
          />
        </ol>
      )}
      {needsNewCopy(state) && (
        <ol className="list-[lower-alpha] space-y-2 pl-5">
          <MoveSteps
            replace
            onClose={() => {
              onClosed('replace')
            }}
          />
        </ol>
      )}
      {device.status === 'waiting' && (
        <ol className="list-[lower-alpha] space-y-2 pl-5">
          <li>
            <span className="flex flex-wrap items-center gap-2">
              Select
              <button
                type="button"
                className="btn px-3 py-1 text-sm"
                onClick={() => {
                  api.deviceAction('settings').catch(() => undefined)
                }}
              >
                Open System Settings
              </button>
            </span>
          </li>
          {device.macos >= 15 ? (
            <>
              <li>The window shows Login Items &amp; Extensions. Scroll down to Camera Extensions.</li>
              <li>Select ⓘ on the Camera Extensions line.</li>
              <li>Turn on EPM2Mod.</li>
              <li>If your Mac asks for your password or Touch ID, give it.</li>
              <li>Select Done.</li>
            </>
          ) : (
            <>
              <li>The window shows Privacy &amp; Security. Scroll down to Security.</li>
              <li>Next to “System software from application EPM2Mod was blocked”, select Allow.</li>
              <li>If your Mac asks for your password or Touch ID, give it.</li>
            </>
          )}
          <li>Come back to this page: step 1 shows On by itself.</li>
        </ol>
      )}
      {device.status === 'waiting' && (
        <p>No EPM2Mod in that window? Come back here, uncheck the box, then check it again.</p>
      )}
      {device.status === 'on' && (
        <>
          <p>
            {running(state)
              ? 'The box is locked while the webcam runs, so your call keeps its picture. To remove the camera from your call apps, select Stop first, then uncheck the box.'
              : 'To remove the camera from your call apps, uncheck the box.'}
          </p>
        </>
      )}
    </div>
  )
}

/** Where each call app chooses its camera. */
function CallApps() {
  return (
    <div className="space-y-2">
      <ul className="list-disc space-y-1 pl-5">
        <li>Zoom: the arrow next to Start Video (or Stop Video), then EPM2Mod E-PM2.</li>
        <li>Meet: in Meet&apos;s camera list, choose EPM2Mod E-PM2.</li>
        <li>FaceTime: the Video menu at the top of the screen, then EPM2Mod E-PM2.</li>
      </ul>
      <p>
        If EPM2Mod E-PM2 is not in the list: in Zoom or FaceTime, leave the call, select Zoom &gt; Quit Zoom (or
        FaceTime &gt; Quit FaceTime) at the top of the screen, open it again, and rejoin. In Meet, reload its tab.
      </p>
    </div>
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
        In the new tab, select Use the camera as a webcam, then check Use in Zoom, Meet and FaceTime.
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

/** The OBS Studio setup: a Media Source on the stream's address, or a Browser source. */
function ObsSteps({ state }: { state: WebcamState }) {
  return (
    <div className="space-y-3">
      <p>
        Show the picture in OBS Studio, once (free, from{' '}
        <a className="underline" href="https://obsproject.com" target="_blank" rel="noreferrer">
          obsproject.com
        </a>
        ). OBS keeps this setup, and the address stays the same each time you select Start.
      </p>
      <ol className="list-[lower-alpha] space-y-2 pl-5">
        <li>
          Open OBS. If it offers its Auto-Configuration Wizard, select No. Find the box named Sources at the bottom of
          the window. Select the + button under it, then Media Source (OBS&apos;s name for a video from a file or an
          address), then OK.
        </li>
        <li className="space-y-2">
          <p>
            A window with the source&apos;s settings opens. Untick the box <strong>Local File</strong>: a box named
            Input appears. Copy the Media Source address, paste it into Input, then select OK:
          </p>
          <Address label="Media Source address" value={`${state.address}/stream.mjpg`} />
        </li>
        <li>
          The camera&apos;s picture shows in OBS within a few seconds, and the line at the top of this page then says
          OBS is receiving it.
        </li>
      </ol>
      <details className="space-y-2">
        <summary className="cursor-pointer underline">OBS still shows black after 10 seconds?</summary>
        <p className="mt-2">
          In Sources, select the Media Source, then the − button to remove it. Select +, then Browser, then OK. A
          Browser source shows the same picture another way. Copy the Browser address into URL, set Width and Height to{' '}
          {state.width === 1920 ? '1920 and 1080' : state.width === 1280 ? '1280 and 720' : '640 and 360'}, and select
          OK:
        </p>
        <Address label="Browser address" value={`${state.address}/`} />
      </details>
    </div>
  )
}

/** Step 1, as it stands for the camera's state. */
function plugStep(status: WebcamState['status']): string {
  switch (status) {
    case 'starting':
      return 'Looking for the camera.'
    case 'streaming':
    case 'stopping':
      return 'The camera is plugged in.'
    case 'waiting':
      return 'Reconnect the camera as the line at the top says.'
    default:
      return "Switch the camera off. Plug its USB cable straight into this Mac, not into a hub or dock. Switch the camera on. On the camera's USB screen, press up or down on the arrow pad to choose MTP, then press OK."
  }
}

/** An address for OBS, with a button that copies it; the button says Copied for 2 seconds. */
function Address({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)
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
              setCopied(true)
              window.setTimeout(() => {
                setCopied(false)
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
