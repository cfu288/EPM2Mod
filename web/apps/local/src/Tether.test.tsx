import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App'
import { api, type TetherState } from './api'

/** A fake `epm2mod serve` for the tether calls: the camera connects at the first poll after Start, a shot adds a
 * photo of two files. */
function server(options: { choose?: string | null; saves?: TetherState['only']; supported?: boolean } = {}) {
  let run: TetherState = {
    status: 'idle',
    folder: '',
    only: 'both',
    available: true,
    supported: options.supported ?? true,
  }
  const started: unknown[] = []
  const reply = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      expect(new Headers(init?.headers).get('X-EPM2-Token')).toBe('secret')
      if (path === '/api/tether') {
        if (run.status === 'waiting')
          run = { ...run, status: 'connected', error: null, camera_saves: options.saves ?? 'both' }
        return reply(run)
      }
      if (path === '/api/tether/start') {
        const body = JSON.parse(init?.body as string) as { folder: string; only: TetherState['only'] }
        started.push(body)
        run = {
          status: 'waiting',
          folder: body.folder,
          only: body.only,
          photos: 0,
          files: 0,
          last: null,
          error: 'no camera in USB mode MTP',
        }
        return reply(run, 202)
      }
      if (path === '/api/tether/shoot') {
        const photos = (run.photos ?? 0) + 1
        run = { ...run, photos, files: photos * 2, last: `${run.folder}/P101000${String(photos)}.ORF` }
        return reply(run)
      }
      if (path === '/api/tether/stop') {
        run = { ...run, status: 'stopped' }
        return reply(run)
      }
      if (path === '/api/tether/choose')
        return options.choose == null
          ? reply({ error: 'the folder dialog is on macOS only' }, 501)
          : reply({ folder: options.choose })
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/cards') return reply([])
      return reply({ error: 'no such call' }, 404)
    }),
  )
  return { started }
}

beforeEach(() => {
  window.location.hash = '#token=secret'
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const folder = () => screen.getByLabelText('Destination folder')

/** Open Tethered shooting from the header's menu (no webcam here: the app opens on the installer). */
async function openTether(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole('heading', { name: 'Where to put the files' })
  await user.click(screen.getByRole('button', { name: 'Menu' }))
  await user.click(await screen.findByRole('menuitemradio', { name: 'Tethered shooting' }))
  await screen.findByLabelText('Destination folder')
}

describe('the tether page', () => {
  it('ignores a second start while the first is pending', async () => {
    server({ choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    await openTether(user)
    await user.click(screen.getByRole('button', { name: 'Choose…' }))
    const start = vi.spyOn(api, 'tetherStart').mockReturnValue(new Promise(() => undefined))
    try {
      const button = screen.getByRole('button', { name: 'Start' })
      await user.dblClick(button)
      expect(button).toBeDisabled()
      expect(start).toHaveBeenCalledTimes(1)
    } finally {
      start.mockRestore()
    }
  })

  it('starts with no folder, connects, takes photos and stops', async () => {
    const { started } = server({ choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    await openTether(user)
    expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled()
    // no app names in the app: the setup gives the same advice for every editor
    expect(document.body.textContent).not.toMatch(/Capture One|Lightroom|Darktable|RawTherapee/)
    expect(screen.getByLabelText('Destination folder')).toHaveAccessibleDescription(
      'Pick a folder your photo editor watches to review each shot as it arrives.',
    )
    await user.click(await screen.findByRole('button', { name: 'Choose…' }))
    await user.click(screen.getByRole('radio', { name: 'JPEG only' }))
    await user.click(screen.getByRole('button', { name: 'Start' }))
    expect(started).toEqual([{ folder: '/path/to/Session/Capture', only: 'jpeg' }])
    expect(screen.getByRole('status')).toHaveTextContent('Waiting for the camera.')
    expect(screen.getByText('no camera in USB mode MTP', { exact: false })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take a photo' })).toBeDisabled()
    await waitFor(
      () => {
        expect(screen.getByRole('status')).toHaveTextContent('Connected.')
      },
      { timeout: 3000 },
    )
    await user.click(screen.getByRole('button', { name: 'Take a photo' }))
    expect(screen.getByText('1 photo received (2 files) (latest: P1010001)')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Stop tethering' }))
    expect(screen.getByRole('status')).toHaveTextContent(
      'Stopped. Your photos are in the folder and you can unplug the camera.',
    )
    await user.click(screen.getByRole('button', { name: 'Change settings' }))
    expect(folder()).toHaveValue('/path/to/Session/Capture')
    expect(folder()).toHaveAttribute('readonly')
    expect(screen.getByRole('radio', { name: 'JPEG only' })).toBeChecked()
  })

  it('warns when the camera saves only a type that Files to copy leaves out', async () => {
    server({ saves: 'jpeg', choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    await openTether(user)
    await user.click(screen.getByRole('button', { name: 'Choose…' }))
    await user.click(screen.getByRole('radio', { name: 'RAW only' }))
    await user.click(screen.getByRole('button', { name: 'Start' }))
    expect(await screen.findByRole('alert', {}, { timeout: 3000 })).toHaveTextContent(
      'The camera is set to JPEG only, so no RAW files will be copied.',
    )
    expect(screen.getByRole('status')).toHaveTextContent('no files match your filter')
    expect(screen.getByRole('button', { name: 'Take a photo' })).toBeDisabled()
  })

  it('waits for a folder, which Choose fills', async () => {
    server({ choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    await openTether(user)
    expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Choose…' }))
    expect(folder()).toHaveValue('/path/to/Session/Capture')
    expect(screen.getByRole('button', { name: 'Start' })).toBeEnabled()
  })

  it('shows why Choose does not work where there is no folder dialog', async () => {
    server()
    const user = userEvent.setup()
    render(<App />)
    await openTether(user)
    await user.click(screen.getByRole('button', { name: 'Choose…' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The folder dialog is on macOS only.')
  })

  it('is not offered while the camera has no tethering, and the firmware steps do not name it (K8, K11)', async () => {
    server({ supported: false })
    const user = userEvent.setup()
    render(<App />)
    await screen.findByRole('heading', { name: 'Where to put the files' })
    expect(screen.getByRole('main')).not.toHaveTextContent(/tether/i)
    await user.click(screen.getByRole('button', { name: 'Menu' }))
    expect(screen.getAllByRole('menuitemradio').map((item) => item.textContent)).toEqual([
      'Install or update firmware',
      'Film simulations',
    ])
  })
})
