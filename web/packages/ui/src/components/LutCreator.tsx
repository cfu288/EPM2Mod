import { useEffect, useReducer, useRef } from 'react'
import { ArrowUpTrayIcon } from '@heroicons/react/20/solid'
import type { CustomLook } from '../lib/customLooks'
import { nameProblem, NAME_BYTES } from '../lib/lookfile'
import { FIT_STEPS, fitInWorker, type FitResult } from '../lib/lut'
import { accuracy, HIGHLIGHT_MISS, lessMeasured } from '../lib/lut/accuracy'
import { fitTime } from '../lib/lut/settings'
import {
  applyCube,
  cubeAdvice,
  cubeProblem,
  defaultName,
  forFinishedPictures,
  haldProblem,
  madeForLinear,
  parseCube,
  parseHald,
  readTable,
  type Cube,
} from '../lib/lut/cube'
import type { FirmwareTables } from '../lib/lut/model'
import { BAND_EDGES, BANDS, bandOf, ROW_GROUPS, type Band } from '../lib/lut/groups'
import { applyGrid } from '../lib/lut/preview'
import { canStart, initial, reduce } from './lutFlow'

/** One photo developed with Natural, painted with the LUT and with the camera's estimate. */
function Preview({ cube, fit, photo }: { cube: Cube; fit: FitResult; photo: string }) {
  const lutRef = useRef<HTMLCanvasElement>(null)
  const camRef = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const image = new Image()
    image.src = photo
    image.onload = () => {
      const width = Math.min(image.naturalWidth, 900)
      const height = Math.round((image.naturalHeight * width) / image.naturalWidth)
      const paints: [HTMLCanvasElement | null, (px: Uint8ClampedArray) => void][] = [
        [
          lutRef.current,
          (px) => {
            for (let p = 0; p < px.length; p += 4) {
              const out = applyCube(cube, (px[p] ?? 0) / 255, (px[p + 1] ?? 0) / 255, (px[p + 2] ?? 0) / 255)
              for (let c = 0; c < 3; c++) px[p + c] = (out[c] ?? 0) * 255
            }
          },
        ],
        [
          camRef.current,
          (px) => {
            applyGrid(fit.grid, px)
          },
        ],
      ]
      for (const [canvas, paint] of paints) {
        const context = canvas?.getContext('2d')
        if (!canvas || !context) continue
        canvas.width = width
        canvas.height = height
        context.drawImage(image, 0, 0, width, height)
        const data = context.getImageData(0, 0, width, height)
        paint(data.data)
        context.putImageData(data, 0, 0)
      }
    }
  }, [cube, fit, photo])
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <figure>
        <canvas ref={lutRef} role="img" aria-label="The photo with your LUT" className="block w-full bg-black" />
        <figcaption className="text-muted mt-2 text-sm">Your LUT</figcaption>
      </figure>
      <figure>
        <canvas
          ref={camRef}
          role="img"
          aria-label="The photo as the camera would make it"
          className="block w-full bg-black"
        />
        <figcaption className="text-muted mt-2 text-sm">Estimate for your camera</figcaption>
      </figure>
    </div>
  )
}

/** The right end of the bars' scale, in ΔE2000: the largest worst 5% of the result's rows, rounded up, and at least
 * SCALE_MIN, so that every bar ends inside the track and the band edges 1, 3 and 5 stay on it. */
const SCALE_MIN = 6
const scaleMax = (rows: readonly { p95: number }[]) =>
  Math.max(SCALE_MIN, Math.ceil(Math.max(0, ...rows.map((g) => g.p95))))
/** The scale's words for the bands, and what a screen reader says for a row in each. */
const BAND_WORDS: Record<Band, string> = {
  same: 'None',
  slight: 'Barely visible',
  noticeable: 'Visible',
  clear: 'Obvious',
}
const BAND_SPOKEN: Record<Band, string> = {
  same: 'no visible difference',
  slight: 'barely visible difference',
  noticeable: 'visible difference',
  clear: 'obvious difference',
}
/** Where a ΔE2000 sits on a bar: each band takes a quarter of the track, linear inside it; the last runs to `max`. */
const pct = (de: number, max: number) => {
  const edges = [0, ...BAND_EDGES, max]
  const v = Math.min(Math.max(de, 0), max)
  const band = Math.min(BAND_EDGES.filter((edge) => v >= edge).length, BAND_EDGES.length)
  const from = edges[band] ?? 0
  const to = edges[band + 1] ?? max
  const quarters = band + (v - from) / (to - from)
  return `${String((100 * quarters) / (edges.length - 1))}%`
}
const rgb = (v: number[], i: number) => `rgb(${[0, 1, 2].map((c) => String(Math.round(v[3 * i + c] ?? 0))).join(' ')})`

/** The band words over the bars, each starting at its edge of the scale. */
function Scale({ max }: { max: number }) {
  const edges = [0, ...BAND_EDGES]
  return (
    <div aria-hidden="true" className="text-muted relative h-4 text-xs">
      {BANDS.map((band, i) => (
        <span key={band} className="absolute pl-1 whitespace-nowrap" style={{ left: pct(edges[i] ?? 0, max) }}>
          {BAND_WORDS[band]}
        </span>
      ))}
    </div>
  )
}

/** What the two shades of a bar stand for. */
function Legend() {
  return (
    <div aria-hidden="true" className="text-muted flex gap-x-4 text-xs">
      <span className="flex items-center gap-x-1.5">
        <span className="bg-ink inline-block h-2.5 w-4" />
        Average
      </span>
      <span className="flex items-center gap-x-1.5">
        <span className="bg-worst inline-block h-2.5 w-4" />
        Worst 5%
      </span>
    </div>
  )
}

/** One row per colour group, the worst first: example colors (your LUT above, the camera below) and a bar. */
function Rows({ fit }: { fit: FitResult }) {
  const rows = ROW_GROUPS.flatMap((id) => fit.score.groups.filter((g) => g.id === id)).sort((a, b) => b.mean - a.mean)
  const max = scaleMax(rows)
  return (
    <section aria-labelledby="lut-rows-heading" className="max-w-3xl">
      <h3 id="lut-rows-heading" className="font-display text-xl font-extrabold tracking-tight">
        LUT fit results
      </h3>
      <div className="mt-3 grid gap-y-2 pb-2 text-sm font-bold sm:grid-cols-[10rem_11rem_minmax(0,1fr)] sm:gap-x-4">
        <span className="hidden sm:block" />
        <span>Your LUT (top) and the camera (bottom)</span>
        <span className="space-y-1">
          <span className="block">Difference</span>
          <span className="block font-normal">
            <Legend />
          </span>
          <span className="hidden font-normal sm:block">
            <Scale max={max} />
          </span>
        </span>
      </div>
      <ul className="divide-rule border-rule divide-y border-y">
        {rows.map((g) => {
          const sw = fit.swatches[g.id]
          return (
            <li
              key={g.id}
              className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 py-2 sm:grid-cols-[10rem_11rem_minmax(0,1fr)]"
            >
              <span className="text-sm">
                {g.label}
                <span className="sr-only">: {BAND_SPOKEN[bandOf(g.mean)]}</span>
              </span>
              <span aria-hidden="true" className="flex gap-1">
                {Array.from({ length: (sw?.lut.length ?? 0) / 3 }, (_, i) => (
                  <span key={i} className="relative block size-8">
                    <span className="block h-1/2" style={{ backgroundColor: rgb(sw?.lut ?? [], i) }} />
                    <span className="block h-1/2" style={{ backgroundColor: rgb(sw?.camera ?? [], i) }} />
                    {/* the line between your LUT and the camera: white, with a faint edge so it shows on light colors */}
                    <span className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-white shadow-[0_0_0_0.5px_rgb(0_0_0/0.35)]" />
                  </span>
                ))}
              </span>
              <span aria-hidden="true" className="col-span-2 sm:col-span-1">
                <span className="sm:hidden">
                  <Scale max={max} />
                </span>
                <span className="bg-track relative block h-3">
                  <span
                    className="bg-worst border-ink-soft absolute inset-y-0 left-0 border-r-2"
                    style={{ width: pct(g.p95, max) }}
                  />
                  <span className="bg-ink absolute inset-y-0 left-0" style={{ width: pct(g.mean, max) }} />
                  {BAND_EDGES.map((edge) => (
                    <span
                      key={edge}
                      className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white"
                      style={{ left: pct(edge, max) }}
                    />
                  ))}
                </span>
              </span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function Result({ fit }: { fit: FitResult }) {
  const warn = lessMeasured(fit.spread, fit.shadowShift)
  return (
    <div className="space-y-4">
      <Rows fit={fit} />
      {warn && (
        <p className="border-ink max-w-2xl border-l-4 pl-4">
          Actual camera colors may differ more than this estimate shows.
        </p>
      )}
      {Math.abs(fit.highlightShift) >= HIGHLIGHT_MISS && (
        <p className="border-ink max-w-2xl border-l-4 pl-4">
          Highlights come out {fit.highlightShift > 0 ? 'lighter' : 'darker'} than in your LUT.
        </p>
      )}
      {fit.atLimit && (
        <p className="border-ink max-w-2xl border-l-4 pl-4">
          The camera cannot change colors as strongly as your LUT does. Strong colors come out closer to the
          camera&apos;s own colors.
        </p>
      )}
      <details className="max-w-3xl">
        <summary className="cursor-pointer text-sm font-bold">Show the numbers</summary>
        <p className="text-muted mt-3 text-sm">
          Below 1 you cannot see a difference. Above 5 the colors look clearly different.
        </p>
        <table className="mt-2 w-full text-sm">
          <thead>
            <tr className="border-ink border-b text-left">
              <th className="py-1 font-bold">Colors</th>
              <th className="py-1 text-right font-bold">Average</th>
              <th className="py-1 text-right font-bold">Worst 5%</th>
              <th className="py-1 pl-3 text-right font-bold">How far the estimate can be off</th>
            </tr>
          </thead>
          <tbody>
            {fit.score.groups.map((g) => (
              <tr key={g.id} className="border-rule border-b">
                <td className={`py-1 ${g.id === 'all' ? 'font-bold' : ''}`}>{g.label}</td>
                <td className="py-1 text-right tabular-nums">{g.mean.toFixed(1)}</td>
                <td className="py-1 text-right tabular-nums">{g.p95.toFixed(1)}</td>
                <td className="text-muted py-1 text-right tabular-nums">
                  {accuracy.groups[g.id]?.p95.toFixed(1) ?? ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

const DROP_ZONE =
  'border-ink-soft hover:border-ink flex max-w-2xl cursor-pointer flex-col items-center gap-2 border-2 border-dashed px-6 py-10 text-center'

function DropZone({ accept, label, onFile }: { accept: string; label: string; onFile: (file?: File) => void }) {
  return (
    <label
      onDragOver={(event) => {
        event.preventDefault()
      }}
      onDrop={(event) => {
        event.preventDefault()
        onFile(event.dataTransfer.files[0])
      }}
      className={DROP_ZONE}
    >
      <ArrowUpTrayIcon aria-hidden="true" className="size-6" />
      <span className="font-bold">{label}</span>
      <input
        type="file"
        accept={accept}
        className="sr-only"
        onChange={(event) => {
          onFile(event.target.files?.[0])
        }}
      />
    </label>
  )
}

interface Props {
  /** The camera's stock tone tables, 'missing' until the reader gives a firmware file, null while they load. */
  firmware: FirmwareTables | 'missing' | null
  /** Read the tables from the reader's firmware file: 'kept' when the browser also stores them, null for a wrong file. */
  onFirmwareFile: (file: File) => Promise<'kept' | 'read' | null>
  /** The address of the page that has the installer. */
  installHref: string
  /** Photos developed with Natural for the preview. */
  photos: readonly string[]
  /** Store the new look (the custom-look repository). */
  onSave: (look: CustomLook) => Promise<void>
  /** What the camera's firmware reads (lib/firmware.ts): the result shows the fit that it gets. */
  level: number
}

/** The LUT of a .cube file with its comment lines, or what to tell the reader when it is not one. */
async function cubeOf(file: File): Promise<{ cube: Cube; header: string } | string> {
  const text = await file.text()
  try {
    return { cube: parseCube(text), header: text.replace(/^(?!\s*#).*$/gm, '') }
  } catch (reason) {
    return cubeProblem(file.name, text, reason instanceof Error ? reason.message : '')
  }
}

/** The LUT of a HaldCLUT picture, its pixels as the file stores them, or what to tell the reader when it is not one. */
async function haldOf(file: File): Promise<{ cube: Cube; header: string } | string> {
  try {
    const bitmap = await createImageBitmap(file, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' })
    const canvas = document.createElement('canvas')
    canvas.width = bitmap.width
    canvas.height = bitmap.height
    const context = canvas.getContext('2d', { willReadFrequently: true })
    if (!context) return haldProblem(file.name)
    context.drawImage(bitmap, 0, 0)
    const image = context.getImageData(0, 0, bitmap.width, bitmap.height)
    return { cube: parseHald(image.width, image.height, image.data, 4), header: '' }
  } catch {
    return haldProblem(file.name)
  }
}

/** Make a film simulation from a .cube LUT or a HaldCLUT picture: fit it to the camera, show how close it gets, name it and save it. */
export function LutCreator({ firmware, onFirmwareFile, installHref, photos, onSave, level }: Props) {
  const [state, dispatch] = useReducer(reduce, photos[0] ?? '', initial)
  const { file, refused, error, note, step, fit, photo, name, firmwareError, firmwareRead } = state
  const shown = level < 2 && fit?.base ? fit.base : fit
  const problem = nameProblem(name)
  const missing = firmware === 'missing'

  const openFirmware = (picked: File | undefined) => {
    if (!picked) return
    void onFirmwareFile(picked).then((result) => {
      dispatch({
        type: 'firmware',
        read: result,
        error: result
          ? null
          : `${picked.name} is not the firmware file. Choose E1019999.BIN from the DCOLYMP folder of your SD card.`,
      })
    })
  }

  /** Stops the worker of the running fit, which a new file has no use for. */
  const running = useRef<AbortController | null>(null)

  const open = (picked: File | undefined) => {
    if (!picked) return
    void (/\.png$/i.test(picked.name) ? haldOf(picked) : cubeOf(picked)).then((lut) => {
      running.current?.abort()
      if (typeof lut === 'string') {
        dispatch({ type: 'lut', file: null, error: lut, note: null })
        return
      }
      const linear = madeForLinear(picked.name, lut.header)
      const read = linear ? { cube: lut.cube, converted: null } : readTable(picked.name, lut.cube)
      const advice = cubeAdvice(picked.name, forFinishedPictures(read.cube), read.converted, linear)
      const chosen = { name: picked.name, cube: read.cube }
      dispatch({
        type: 'lut',
        file: advice?.stop ? null : chosen,
        error: advice?.stop ? advice.text : null,
        note: advice && !advice.stop ? advice.text : null,
        name: defaultName(picked.name),
        ...(advice?.stop && { refused: chosen }),
      })
    })
  }

  const start = () => {
    if (!file || !firmware || missing || !canStart(state)) return
    dispatch({ type: 'start' })
    running.current = new AbortController()
    fitInWorker(
      file.cube,
      firmware,
      (done) => {
        dispatch({ type: 'progress', file, step: done })
      },
      running.current.signal,
    ).then(
      (result) => {
        dispatch({ type: 'fitted', file, fit: result })
      },
      () => {
        dispatch({ type: 'failed', file, error: 'This LUT does not fit the camera.' })
      },
    )
  }

  const save = () => {
    if (!fit || !file || problem) return
    void onSave({
      id: `${String(Date.now())}-${Math.random().toString(36).slice(2, 8)}`,
      name,
      record: fit.record,
      ...(fit.base && { base: fit.base.record }),
      summary: { grade: fit.score.grade, groups: fit.score.groups },
      source: file.name,
      date: new Date().toISOString(),
    }).then(() => {
      dispatch({ type: 'saved', file })
    })
  }

  return (
    <div className="space-y-6">
      {missing ? (
        <>
          <p className="max-w-2xl">
            Select your camera&apos;s firmware file (DCOLYMP/E1019999.BIN from the SD card you used to install EPM2Mod).
            If you deleted it, the{' '}
            <a href={installHref} className="hover:text-ink-soft underline">
              installer
            </a>{' '}
            can write a fresh copy. Your file stays in your browser and is never uploaded.
          </p>
          <DropZone accept=".bin" label="Drop E1019999.BIN here or choose it." onFile={openFirmware} />
          {firmwareError && (
            <p role="alert" className="max-w-2xl font-bold">
              {firmwareError}
            </p>
          )}
        </>
      ) : (
        firmware && (
          <>
            {firmwareRead && (
              <p role="status" className="border-ink max-w-2xl border-l-4 pl-4">
                {firmwareRead === 'kept'
                  ? 'Firmware file read. You do not need it again in this browser.'
                  : 'Firmware file read.'}
              </p>
            )}
            <DropZone
              accept=".cube,.png"
              label={file ? file.name : 'Drop a .cube or HaldCLUT .png file here or choose one.'}
              onFile={open}
            />
            <p className="text-muted max-w-2xl text-sm">
              Use a LUT made for finished sRGB pictures, not for log or linear footage.
            </p>
            {error && (
              <p role="alert" className="max-w-2xl font-bold">
                {error}
              </p>
            )}
            {refused && (
              <button
                type="button"
                onClick={() => {
                  dispatch({ type: 'override' })
                }}
                className="btn self-start px-3 py-1 text-sm"
              >
                It is made for finished pictures: fit it anyway
              </button>
            )}
            {note && <p className="border-ink max-w-2xl border-l-4 pl-4">{note}</p>}
            <button
              type="button"
              disabled={!canStart(state)}
              onClick={start}
              className="btn bg-ink hover:text-ink justify-center px-6 py-3 text-base text-white hover:bg-white disabled:bg-white disabled:opacity-100"
            >
              Generate film simulation from LUT
            </button>
          </>
        )
      )}
      {step !== null && (
        <div className="max-w-2xl">
          <p>
            Fitting your film simulation. This takes about {fitTime()} on a fast computer and longer on older hardware.
          </p>
          {/* past the counted steps, a bar without a value shows that the fit still runs */}
          <progress
            className="accent-ink mt-2 w-full"
            max={FIT_STEPS}
            value={step < FIT_STEPS ? step : undefined}
            aria-label="Fit progress"
          />
        </div>
      )}
      {shown && file && (
        <>
          <Result fit={shown} />
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Photo">
              {photos.map((url, i) => (
                <button
                  key={url}
                  type="button"
                  aria-pressed={photo === url}
                  onClick={() => {
                    dispatch({ type: 'photo', photo: url })
                  }}
                  className="btn aria-pressed:bg-ink px-3 py-1 text-sm aria-pressed:text-white"
                >
                  {i + 1}
                </button>
              ))}
            </div>
            <Preview cube={file.cube} fit={shown} photo={photo} />
          </div>
          <label className="block max-w-md">
            <span className="font-bold">Name on the camera</span>
            <input
              type="text"
              value={name}
              maxLength={NAME_BYTES}
              onChange={(event) => {
                dispatch({ type: 'name', name: event.target.value })
              }}
              className="border-ink mt-2 block w-full border px-3 py-2"
            />
            <span className="text-muted mt-1 block text-sm">
              {problem ?? `Use up to ${String(NAME_BYTES)} characters.`}
            </span>
          </label>
          <button
            type="button"
            disabled={problem !== null}
            onClick={save}
            className="btn bg-ink hover:text-ink justify-center px-6 py-3 text-base text-white hover:bg-white disabled:bg-white disabled:opacity-100"
          >
            Save the film simulation
          </button>
        </>
      )}
    </div>
  )
}
