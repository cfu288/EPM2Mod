import { useCallback, useEffect, useReducer, useState } from 'react'
import { api } from './api'
import { alarming, detail, initialWebcam, reduceWebcam, running, sentence, type WebcamState } from './webcam'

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

  const unavailable = state.status === 'unavailable'
  return (
    <section aria-labelledby="webcam-title" className="space-y-6">
      <h1 id="webcam-title" className="font-display text-3xl font-extrabold tracking-tight">
        Use the camera as a webcam
      </h1>
      <p role="status" className={alarming(state) ? 'border-ink border-l-4 pl-3 font-bold' : ''}>
        {sentence(state)}
      </p>
      {detail(state) && <p className="text-sm">{detail(state)}</p>}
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
          <li className="space-y-2">
            <p>{plugStep(state.status)}</p>
            {!live && (
              <p className="text-sm">
                If the USB screen does not appear, set USB Mode to Auto on the camera: MENU, Custom Menu, tab U, USB
                Mode, Auto. If the menu has no Custom Menu, first turn it on: MENU, Setup Menu, Menu Display, Custom
                Menu Display, On. If you chose Storage by mistake, unplug the cable and plug it in again with the camera
                off.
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
                To change the size or go back, select Stop first. Stop ends the picture in OBS and in the call until you
                select Start again.
              </p>
            )}
          </li>
          {state.status === 'streaming' && state.viewers > 0 ? (
            <li>OBS shows the picture.</li>
          ) : state.obsSeen ? (
            <li>OBS is set up: it keeps its setup, and shows the picture again after Start.</li>
          ) : (
            <li className="space-y-3">
              <p>
                Show the picture in OBS Studio, once (free, from{' '}
                <a className="underline" href="https://obsproject.com" target="_blank" rel="noreferrer">
                  obsproject.com
                </a>
                ). OBS keeps this setup, and the address stays the same each time you select Start.
              </p>
              <ol className="list-[lower-alpha] space-y-2 pl-5">
                <li>
                  Open OBS. If it offers its Auto-Configuration Wizard, select No. Find the box named Sources at the
                  bottom of the window. Select the + button under it, then Media Source (OBS&apos;s name for a video
                  from a file or an address), then OK.
                </li>
                <li className="space-y-2">
                  <p>
                    A window with the source&apos;s settings opens. Untick the box <strong>Local File</strong>: a box
                    named Input appears. Copy the Media Source address, paste it into Input, then select OK:
                  </p>
                  <Address label="Media Source address" value={`${state.address}/stream.mjpg`} />
                </li>
                <li>
                  The camera&apos;s picture shows in OBS within a few seconds, and the line at the top of this page then
                  says OBS is receiving it.
                </li>
              </ol>
              <details className="space-y-2">
                <summary className="cursor-pointer underline">OBS still shows black after 10 seconds?</summary>
                <p className="mt-2">
                  In Sources, select the Media Source, then the − button to remove it. Select +, then Browser, then OK.
                  A Browser source shows the same picture another way. Copy the Browser address into URL, set Width and
                  Height to{' '}
                  {state.width === 1920 ? '1920 and 1080' : state.width === 1280 ? '1280 and 720' : '640 and 360'}, and
                  select OK:
                </p>
                <Address label="Browser address" value={`${state.address}/`} />
              </details>
            </li>
          )}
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
                Settings, then Video; in FaceTime, the Video menu. If it is not in the list, quit the call app and open
                it again.
              </li>
            </ol>
          </li>
        </ol>
      )}

      {state.problem !== 'firmware' && (
        <div>
          <button type="button" onClick={onBack} disabled={live} className={secondary}>
            Back to the installer
          </button>
        </div>
      )}
    </section>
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
