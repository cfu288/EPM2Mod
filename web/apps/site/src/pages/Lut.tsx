import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { ArrowUpTrayIcon } from '@heroicons/react/20/solid'
import {
  accuracy,
  applyCube,
  applyGrid,
  cautions,
  FIT_STEPS,
  fitInWorker,
  misses,
  NAME_BYTES,
  nameProblem,
  parseCube,
  registerFilm,
  type Cube,
  type FirmwareTables,
  type FitDone,
  type Grade,
} from '@epm2mod/ui'
import photos from '../filmPhotos.json'
import { useLikes } from '../likes'
import { asset } from '../router'

const LookPack = lazy(() => import('../LookPack').then((module) => ({ default: module.LookPack })))

const LUT_ID = 'your-lut'
const scenes = (photos as { id: string; looks: Record<string, string> }[]).flatMap((scene) =>
  scene.looks.natural ? [{ id: scene.id, natural: scene.looks.natural }] : [],
)

const GRADES: Record<Grade, { title: string; text: string }> = {
  close: { title: 'Close match', text: 'Most colors will look the same as your LUT, side by side.' },
  approximate: { title: 'Approximate match', text: 'The character comes through; some colors differ at a glance.' },
  poor: { title: 'Not a good match', text: 'The camera cannot make this look closely. Check the colors below.' },
}

type Firmware = FirmwareTables | 'missing' | null

function useFirmware(): Firmware {
  const [tables, setTables] = useState<Firmware>(null)
  useEffect(() => {
    fetch(asset('lut/firmware-tables.json'))
      .then(async (response): Promise<Firmware> =>
        response.ok ? ((await response.json()) as FirmwareTables) : 'missing',
      )
      .catch((): Firmware => 'missing')
      .then(setTables, () => undefined)
  }, [])
  return tables
}

const toBlob = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes))

/** One photo developed with Natural, shown with the LUT and with the camera's estimate. */
function Preview({ cube, fit, scene }: { cube: Cube; fit: FitDone; scene: string }) {
  const lutRef = useRef<HTMLCanvasElement>(null)
  const camRef = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const image = new Image()
    image.src = asset(scene)
    image.onload = () => {
      const width = Math.min(image.naturalWidth, 900)
      const height = Math.round((image.naturalHeight * width) / image.naturalWidth)
      for (const [canvas, paint] of [
        [
          lutRef.current,
          (px: Uint8ClampedArray) => {
            for (let p = 0; p < px.length; p += 4) {
              const out = applyCube(cube, (px[p] ?? 0) / 255, (px[p + 1] ?? 0) / 255, (px[p + 2] ?? 0) / 255)
              for (let c = 0; c < 3; c++) px[p + c] = (out[c] ?? 0) * 255
            }
          },
        ],
        [
          camRef.current,
          (px: Uint8ClampedArray) => {
            applyGrid(fit.grid, px)
          },
        ],
      ] as const) {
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
  }, [cube, fit, scene])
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
        <figcaption className="text-muted mt-2 text-sm">On the camera (estimate)</figcaption>
      </figure>
    </div>
  )
}

function Result({ fit }: { fit: FitDone }) {
  const grade = GRADES[fit.score.grade]
  const lines = misses(fit.score)
  const warnings = cautions(fit.spread, fit.shadowShift)
  const top = Math.max(6, ...fit.score.groups.map((g) => g.p95))
  return (
    <div className="space-y-5">
      <div>
        <p className="font-display text-2xl font-extrabold tracking-tight">{grade.title}</p>
        <p className="text-ink-soft mt-1">{grade.text}</p>
      </div>
      {lines.length > 0 && (
        <ul className="list-disc space-y-1 pl-5">
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      {warnings.map((line) => (
        <p key={line} className="border-ink max-w-2xl border-l-4 pl-4">
          {line}
        </p>
      ))}
      <table className="w-full max-w-3xl text-sm">
        <caption className="text-muted mb-2 text-left">
          Color difference ΔE2000 from your LUT: below 1 is invisible, 2 to 3 shows side by side, 5 and up is a
          different color.
        </caption>
        <thead>
          <tr className="border-ink border-b text-left">
            <th className="py-1 font-bold">Colors</th>
            <th className="py-1 text-right font-bold">Average</th>
            <th className="py-1 text-right font-bold">Worst 5%</th>
            <th className="py-1 pl-3 text-right font-bold">Camera may differ by about</th>
            <th className="w-1/4 py-1">
              <span className="sr-only">Bar</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {fit.score.groups.map((g) => (
            <tr key={g.id} className="border-rule border-b">
              <td className={`py-1 ${g.id === 'all' ? 'font-bold' : ''}`}>{g.label}</td>
              <td className="py-1 text-right tabular-nums">{g.mean.toFixed(1)}</td>
              <td className="py-1 text-right tabular-nums">{g.p95.toFixed(1)}</td>
              <td className="text-muted py-1 text-right tabular-nums">{accuracy.groups[g.id]?.p95.toFixed(1) ?? ''}</td>
              <td className="py-1 pl-3" aria-hidden="true">
                <div className="relative h-3">
                  <div
                    className="bg-rule absolute inset-y-0 left-0"
                    style={{ width: `${String((100 * g.p95) / top)}%` }}
                  />
                  <div
                    className={`absolute inset-y-0 left-0 ${g.mean >= 3 ? 'bg-ink' : 'bg-ink-soft'}`}
                    style={{ width: `${String((100 * g.mean) / top)}%` }}
                  />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-muted max-w-3xl text-sm">
        Computed with a model of the camera, not checked on a camera. On film simulations it was not fitted to, the
        camera came within {accuracy.heldout.mean.toFixed(1)} of the model on average, and within{' '}
        {accuracy.heldout.p95.toFixed(1)} for 95% of colors. Fitted in {fit.seconds.toFixed(0)} s
        {fit.mono ? ', as black and white' : ''}.
      </p>
    </div>
  )
}

export function Lut() {
  const firmware = useFirmware()
  const [liked] = useLikes()
  const [file, setFile] = useState<{ name: string; text: string; cube: Cube } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<number | null>(null)
  const [fit, setFit] = useState<FitDone | null>(null)
  const [scene, setScene] = useState(scenes[0]?.natural ?? '')
  const [name, setName] = useState('')
  const [packed, setPacked] = useState(false)
  const problem = nameProblem(name)

  const open = (picked: File | undefined) => {
    if (!picked) return
    void picked.text().then((text) => {
      setFit(null)
      setPacked(false)
      setDone(null)
      try {
        setFile({ name: picked.name, text, cube: parseCube(text) })
        setError(null)
        setName(
          picked.name
            .replace(/\.cube$/i, '')
            .replace(/[^\x20-\x7e]/g, '')
            .slice(0, NAME_BYTES),
        )
      } catch (e) {
        setFile(null)
        setError(`${picked.name}: ${e instanceof Error ? e.message : String(e)}`)
      }
    })
  }

  const start = () => {
    if (!file || !firmware || firmware === 'missing') return
    setDone(0)
    setError(null)
    fitInWorker(file.text, firmware, setDone).then(
      (result) => {
        setFit(result)
        setDone(null)
      },
      (e: unknown) => {
        setError(`The LUT could not be fitted: ${e instanceof Error ? e.message : String(e)}`)
        setDone(null)
      },
    )
  }

  const addToPack = () => {
    if (!fit || problem) return
    registerFilm({ id: LUT_ID, name, film: name, kind: 'Your LUT', note: '', record: toBlob(fit.record) })
    setPacked(true)
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8 lg:py-16">
      <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">Bring Your Own LUT</h1>
      <p className="text-ink-soft mt-4 max-w-2xl">
        Turn a .cube LUT into a film simulation for your camera&apos;s ART menu. The fit runs in your browser; your file
        is not uploaded.
      </p>

      {firmware === 'missing' && (
        <p role="alert" className="border-ink mt-8 max-w-2xl border-l-4 pl-4 font-bold">
          This page needs a data file that is not on this site yet (the camera&apos;s stock tone tables). Fitting is not
          available here.
        </p>
      )}

      <section aria-labelledby="lut-file" className="mt-12">
        <h2 id="lut-file" className="section-title">
          1. Your LUT
        </h2>
        <label
          onDragOver={(event) => {
            event.preventDefault()
          }}
          onDrop={(event) => {
            event.preventDefault()
            open(event.dataTransfer.files[0])
          }}
          className="border-ink-soft hover:border-ink mt-6 flex max-w-2xl cursor-pointer flex-col items-center gap-2 border-2 border-dashed px-6 py-10 text-center"
        >
          <ArrowUpTrayIcon aria-hidden="true" className="size-6" />
          <span className="font-bold">{file ? file.name : 'Drop a .cube file here, or choose one'}</span>
          <span className="text-muted text-sm">1-D or 3-D, up to 129 points per side</span>
          <input
            type="file"
            accept=".cube"
            className="sr-only"
            onChange={(event) => {
              open(event.target.files?.[0])
            }}
          />
        </label>
        {error && (
          <p role="alert" className="mt-4 max-w-2xl font-bold">
            {error}
          </p>
        )}
        <fieldset className="mt-6 max-w-2xl">
          <legend className="font-bold">What the LUT expects</legend>
          <label className="mt-2 flex items-center gap-2">
            <input type="radio" name="input" defaultChecked />
            sRGB / Rec.709: a LUT for photos, made for ordinary pictures
          </label>
          <p className="text-muted mt-1 text-sm">Log LUTs (V-Log, S-Log3, LogC and the like) are not supported yet.</p>
        </fieldset>
        <button
          type="button"
          disabled={!file || done !== null || !firmware || firmware === 'missing'}
          onClick={start}
          className="btn bg-ink hover:text-ink mt-6 justify-center px-6 py-3 text-base text-white hover:bg-white disabled:opacity-40"
        >
          Fit to the camera
        </button>
        {done !== null && (
          <div className="mt-6 max-w-2xl">
            <p>
              Fitting, step {Math.max(done, 1)} of {FIT_STEPS}. This takes one to two minutes.
            </p>
            <progress
              className="accent-ink mt-2 w-full"
              max={FIT_STEPS}
              value={Math.max(done - 1, 0)}
              aria-label="Fit progress"
            />
          </div>
        )}
      </section>

      {fit && file && (
        <>
          <section aria-labelledby="lut-result" className="mt-16">
            <h2 id="lut-result" className="section-title">
              2. How close the camera gets
            </h2>
            <div className="mt-6">
              <Result fit={fit} />
            </div>
          </section>

          <section aria-labelledby="lut-preview" className="mt-16">
            <h2 id="lut-preview" className="section-title">
              3. Preview
            </h2>
            <p className="text-ink-soft mt-2 max-w-2xl text-sm">
              A photo the camera developed with Natural, with your LUT and as the camera would make it. The camera side
              is an estimate.
            </p>
            <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Photo">
              {scenes.map((s, i) => (
                <button
                  key={s.id}
                  type="button"
                  aria-pressed={scene === s.natural}
                  onClick={() => {
                    setScene(s.natural)
                  }}
                  className="btn aria-pressed:bg-ink px-3 py-1 text-sm aria-pressed:text-white"
                >
                  {i + 1}
                </button>
              ))}
            </div>
            <div className="mt-4">
              <Preview cube={file.cube} fit={fit} scene={scene} />
            </div>
          </section>

          <section aria-labelledby="lut-pack" className="mt-16">
            <h2 id="lut-pack" className="section-title">
              4. Add it to a look pack
            </h2>
            <label className="mt-6 block max-w-md">
              <span className="font-bold">Name on the camera</span>
              <input
                type="text"
                value={name}
                maxLength={NAME_BYTES}
                disabled={packed}
                onChange={(event) => {
                  setName(event.target.value)
                }}
                className="border-ink mt-2 block w-full border px-3 py-2"
              />
              <span className="text-muted mt-1 block text-sm">
                {problem ?? `Up to ${String(NAME_BYTES)} characters.`}
              </span>
            </label>
            {packed ? (
              <Suspense fallback={<p className="text-muted mt-6">Loading…</p>}>
                <p className="text-ink-soft mt-6 max-w-2xl text-sm">
                  {name} is in ART 1. Drag it to the entry you want, then download the look pack.
                </p>
                <LookPack liked={liked} first={LUT_ID} />
              </Suspense>
            ) : (
              <button
                type="button"
                disabled={problem !== null}
                onClick={addToPack}
                className="btn bg-ink hover:text-ink mt-6 justify-center px-6 py-3 text-base text-white hover:bg-white disabled:opacity-40"
              >
                Choose its ART entry
              </button>
            )}
          </section>
        </>
      )}
    </div>
  )
}
