import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { CustomLook } from '../lib/customLooks'
import { FIT_STEPS, fitInWorker, type FitDone } from '../lib/lut'
import { SYNTHETIC_TABLES } from '../test/lutTables'
import { fitTime, SETTINGS } from '../lib/lut/settings'
import { LutCreator } from './LutCreator'

// jsdom has no Web Worker: the test ends each fit itself
vi.mock('../lib/lut', async (original) => ({ ...(await original()), fitInWorker: vi.fn() }))

interface Started {
  onProgress: (step: number) => void
  signal: AbortSignal | undefined
  resolve: (fit: FitDone) => void
  reject: (reason: Error) => void
}
const started: Started[] = []
beforeEach(() => {
  started.length = 0
  vi.mocked(fitInWorker).mockImplementation(
    (_cube, _firmware, onProgress, signal) =>
      new Promise((resolve, reject) => started.push({ onProgress, signal, resolve, reject })),
  )
})

/** A fit's result whose record is the one byte `mark`. */
const fitOf = (mark: number): FitDone => ({
  type: 'done',
  seconds: 1,
  record: Uint8Array.from([mark]),
  score: {
    grade: 'close',
    natural: { mean: 0.5, p95: 1 },
    groups: [{ id: 'all', label: 'All colors', n: 9, mean: 0.5, p95: 1 }],
  },
  mono: false,
  grid: new Float32Array(0),
  spread: 0,
  shadowShift: 0,
  highlightShift: 0,
  atLimit: false,
  swatches: {},
})
const cube = (name: string) => new File(['LUT_1D_SIZE 2\n0 0 0\n1 1 1\n'], name, { type: 'text/plain' })

function setup(level = 2) {
  const saved: CustomLook[] = []
  const user = userEvent.setup()
  const view = render(
    <LutCreator
      firmware={SYNTHETIC_TABLES}
      onFirmwareFile={() => Promise.resolve(null)}
      installHref="/install"
      photos={[]}
      onSave={(look) => {
        saved.push(look)
        return Promise.resolve()
      }}
      level={level}
    />,
  )
  const choose = async (name: string) => {
    const input = view.container.querySelector<HTMLInputElement>('input[accept=".cube,.png"]')
    if (!input) throw new Error('no LUT input')
    await user.upload(input, cube(name))
    await screen.findByText(name)
  }
  const generate = () => screen.getByRole('button', { name: 'Generate film simulation from LUT' })
  return { saved, user, choose, generate }
}

describe('LutCreator', () => {
  it('fits the chosen LUT, shows the progress and the result, and saves it under the name', async () => {
    const { saved, user, choose, generate } = setup()
    expect(generate()).toBeDisabled()
    await choose('Provia to Plain sRGB.cube')
    await user.click(generate())
    expect(generate()).toBeDisabled()
    expect(screen.getByRole('progressbar')).toHaveValue(0)
    act(() => started[0]?.onProgress(350))
    expect(screen.getByRole('progressbar')).toHaveValue(350)
    // the four fits are done, and the runs for the grays go on
    act(() => started[0]?.onProgress(FIT_STEPS))
    expect(screen.getByRole('progressbar')).not.toHaveAttribute('value')
    act(() => started[0]?.resolve(fitOf(1)))
    expect(await screen.findByText('Show the numbers')).toBeInTheDocument()
    expect(screen.queryByRole('progressbar')).toBeNull()
    expect(screen.getByLabelText(/^Name on the camera/)).toHaveValue('Plain')
    await user.click(screen.getByRole('button', { name: 'Save the film simulation' }))
    expect(saved).toMatchObject([{ name: 'Plain', record: Uint8Array.from([1]), source: 'Provia to Plain sRGB.cube' }])
    // ready for the next LUT
    await waitFor(() => {
      expect(screen.queryByText('Show the numbers')).toBeNull()
    })
    expect(screen.getByText('Drop a .cube or HaldCLUT .png file here or choose one.')).toBeInTheDocument()
  })

  it('shows the fit that the firmware version gets, and saves both', async () => {
    const { saved, user, choose, generate } = setup(1)
    await choose('Two.cube')
    await user.click(generate())
    const base = { ...fitOf(1), atLimit: true }
    act(() => started.at(-1)?.resolve({ ...fitOf(2), base }))
    expect(await screen.findByText(/The camera cannot change colors as strongly/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Save the film simulation' }))
    expect(saved).toMatchObject([{ record: Uint8Array.from([2]), base: Uint8Array.from([1]) }])
  })

  it('says when highlights differ from the LUT and when the LUT asks for more than the camera gives', async () => {
    const { user, choose, generate } = setup()
    await choose('Dim.cube')
    await user.click(generate())
    act(() => started[0]?.resolve({ ...fitOf(1), highlightShift: 2.6, atLimit: true }))
    expect(await screen.findByText('Highlights come out lighter than in your LUT.')).toBeInTheDocument()
    expect(screen.getByText(/The camera cannot change colors as strongly as your LUT does/)).toBeInTheDocument()
  })

  it('shows neither note for a fit within the camera', async () => {
    const { user, choose, generate } = setup()
    await choose('Plain.cube')
    await user.click(generate())
    act(() => started[0]?.resolve({ ...fitOf(1), highlightShift: -1.9 }))
    expect(await screen.findByText('Show the numbers')).toBeInTheDocument()
    expect(screen.queryByText(/Highlights come out/)).not.toBeInTheDocument()
    expect(screen.queryByText(/The camera cannot change colors/)).not.toBeInTheDocument()
  })

  it('states the fit time that lut tune measured, rounded up to 10 seconds', async () => {
    expect([fitTime(1), fitTime(48), fitTime(50), fitTime(60), fitTime(61), fitTime(120)]).toEqual([
      '10 seconds',
      '50 seconds',
      '50 seconds',
      '1 minute',
      '70 seconds',
      '2 minutes',
    ])
    const { user, choose, generate } = setup()
    await choose('Plain.cube')
    await user.click(generate())
    expect(
      screen.getByText(new RegExp(`This takes about ${fitTime(SETTINGS.seconds)} on a fast computer`)),
    ).toBeInTheDocument()
  })

  it('fits a refused LUT when the reader says it is made for finished pictures', async () => {
    const { user, generate } = setup()
    const input = document.querySelector<HTMLInputElement>('input[accept=".cube,.png"]')
    if (!input) throw new Error('no LUT input')
    await user.upload(input, cube('velvia_sRGB.cube'))
    expect(await screen.findByRole('alert')).toHaveTextContent('made for pictures with a linear tone curve')
    expect(generate()).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'It is made for finished pictures: fit it anyway' }))
    expect(screen.queryByRole('alert')).toBeNull()
    expect(generate()).toBeEnabled()
  })

  it('refuses a .png that is not a HaldCLUT picture, with what to choose', async () => {
    const { user } = setup()
    const input = document.querySelector<HTMLInputElement>('input[accept=".cube,.png"]')
    if (!input) throw new Error('no LUT input')
    await user.upload(input, new File(['not a picture'], 'photo.png', { type: 'image/png' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'photo.png is not a HaldCLUT. Choose a HaldCLUT .png file (a square picture, such as 512 or 1728 pixels wide) or a .cube file.',
    )
  })

  it('says so when the LUT cannot be fitted', async () => {
    const { user, choose, generate } = setup()
    await choose('Plain.cube')
    await user.click(generate())
    act(() => started[0]?.reject(new Error('no fit')))
    expect(await screen.findByRole('alert')).toHaveTextContent('This LUT does not fit the camera.')
    expect(generate()).toBeEnabled()
  })

  it('stops the fit when another LUT is chosen, and never shows or saves its result for the new file', async () => {
    const { saved, user, choose, generate } = setup()
    await choose('First.cube')
    await user.click(generate())
    await choose('Second.cube')
    expect(started[0]?.signal?.aborted).toBe(true)
    expect(screen.queryByRole('progressbar')).toBeNull()
    // a fit that ends all the same is not the new file's
    act(() => {
      started[0]?.onProgress(600)
      started[0]?.resolve(fitOf(1))
    })
    await act(() => Promise.resolve())
    expect(screen.queryByRole('progressbar')).toBeNull()
    expect(screen.queryByText('Show the numbers')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Save the film simulation' })).toBeNull()
    // the new file gets its own fit
    await user.click(generate())
    expect(started).toHaveLength(2)
    act(() => started[1]?.resolve(fitOf(2)))
    await user.click(await screen.findByRole('button', { name: 'Save the film simulation' }))
    expect(saved).toMatchObject([{ record: Uint8Array.from([2]), source: 'Second.cube' }])
  })
})
