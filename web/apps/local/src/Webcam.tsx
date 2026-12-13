import { useCallback, useEffect, useReducer } from 'react'
import { api } from './api'
import { alarming, detail, initialWebcam, reduceWebcam, running, sentence, type WebcamState } from './webcam'

const primary =
  'btn bg-ink hover:text-ink disabled:bg-rule justify-center px-6 py-3 text-base text-white hover:bg-white'
const secondary = 'btn justify-center px-6 py-3 text-base'
const SIZES: { width: WebcamState['width']; label: string }[] = [
  { width: 1920, label: 'Full HD (1920 × 1080)' },
  { width: 1280, label: 'HD (1280 × 720), recommended' },
  { width: 640, label: 'Small (640 × 360), if the picture stutters' },
]

/** The Webcam screen: start and stop the camera as a webcam, see it, and copy its address into OBS. */
export function Webcam({ onBack }: { onBack: () => void }) {
  const [state, dispatch] = useReducer(reduceWebcam, initialWebcam)
  const address = `${window.location.origin}/webcam/stream.mjpg`
  const live = running(state)

  const poll = useCallback(() => {
    api.webcam().then(
      (s) => {
        dispatch({ type: 'server', status: s.status, error: s.error, fps: s.fps, viewers: s.viewers })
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

      {state.status === 'streaming' && (
        <img
          src="/webcam/stream.mjpg?preview"
          alt="What the camera sees"
          className="border-ink w-full border bg-black"
        />
      )}

      {!unavailable && (
        <ol className="list-decimal space-y-4 pl-5">
          <li>
            {state.status === 'streaming'
              ? 'The camera is plugged in.'
              : 'Switch the camera off, plug it into this computer with its USB cable, and switch it on. If the camera asks how to connect, choose MTP (not Storage).'}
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
                To change the size or go back, select Stop first: Stop ends the picture in OBS and in the call until you
                select Start again.
              </p>
            )}
          </li>
          <li className="space-y-2">
            <p>
              Show the picture in OBS Studio (free, from{' '}
              <a className="underline" href="https://obsproject.com" target="_blank" rel="noreferrer">
                obsproject.com
              </a>
              ):
            </p>
            <ol className="list-[lower-alpha] space-y-1 pl-5">
              <li>In OBS, find the Sources box and select + under it, then Media Source.</li>
              <li>Keep the name it offers and select OK.</li>
              <li>
                Untick Local File, paste the address below into Input, and select OK. Once OBS shows the picture, the
                line at the top of this page says OBS is receiving it.
              </li>
            </ol>
            <div className="flex flex-wrap items-center gap-2">
              <code className="border-ink border px-2 py-1 text-sm break-all">{address}</code>
              <button
                type="button"
                className="btn px-3 py-1 text-sm"
                onClick={() => {
                  navigator.clipboard.writeText(address).then(
                    () => {
                      dispatch({ type: 'copied', on: true })
                    },
                    () => undefined,
                  )
                }}
              >
                {state.copied ? 'Copied' : 'Copy the address'}
              </button>
            </div>
            <p>
              For Zoom or Meet: in OBS's Controls box select Start Virtual Camera, then choose OBS Virtual Camera as the
              camera in the call. The first time, OBS may ask you to allow its virtual camera: follow the steps OBS
              shows. The call app may need a restart before OBS Virtual Camera shows in its list.
            </p>
          </li>
        </ol>
      )}

      <div>
        <button type="button" onClick={onBack} disabled={live} className={secondary}>
          Back to the installer
        </button>
      </div>
    </section>
  )
}
