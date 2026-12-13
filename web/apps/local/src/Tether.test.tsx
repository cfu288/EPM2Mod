import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import App from './App'
import type { TetherState } from './api'

/** A fake `epm2mod serve` for the tether calls: the camera connects at the first poll after Start, a shot adds a
 * photo of two files. */
function server(options: { choose?: string | null; saves?: TetherState['only']; available?: boolean } = {}) {
  let run: TetherState = { status: 'idle', folder: '', only: 'both', available: options.available ?? true }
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
  window.location.hash = '#token=secret&page=tether'
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const folder = () => screen.getByLabelText('Folder for the photos')

describe('the tether page', () => {
  it('starts with no folder, connects, takes photos and stops', async () => {
    const { started } = server({ choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    await screen.findByLabelText('Folder for the photos')
    expect(screen.getByRole('button', { name: 'Start' })).toBeDisabled()
    await user.click(await screen.findByRole('button', { name: 'Choose…' }))
    await user.click(screen.getByRole('radio', { name: 'JPEG only' }))
    await user.click(screen.getByRole('button', { name: 'Start' }))
    expect(started).toEqual([{ folder: '/path/to/Session/Capture', only: 'jpeg' }])
    expect(screen.getByRole('status')).toHaveTextContent('Waiting for the camera.')
    expect(screen.getByText('no camera in USB mode MTP', { exact: false })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take a photo' })).toBeDisabled()
    await waitFor(
      () => {
        expect(screen.getByRole('status')).toHaveTextContent('Connected to the camera.')
      },
      { timeout: 3000 },
    )
    await user.click(screen.getByRole('button', { name: 'Take a photo' }))
    expect(screen.getByText('1 photo received (2 files), the last one P1010001')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Stop tethering' }))
    expect(screen.getByRole('status')).toHaveTextContent(
      'Stopped. The photos received are in the folder. You can unplug the camera.',
    )
    await user.click(screen.getByRole('button', { name: 'Change folder or settings' }))
    expect(folder()).toHaveValue('/path/to/Session/Capture')
    expect(folder()).toHaveAttribute('readonly')
    expect(screen.getByRole('radio', { name: 'JPEG only' })).toBeChecked()
  })

  it('warns when the camera saves only a type that Files to keep leaves out', async () => {
    server({ saves: 'jpeg', choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Choose…' }))
    await user.click(screen.getByRole('radio', { name: 'RAW only' }))
    await user.click(screen.getByRole('button', { name: 'Start' }))
    expect(await screen.findByRole('alert', {}, { timeout: 3000 })).toHaveTextContent(
      'The camera saves JPEG only, and you keep RAW only.',
    )
    expect(screen.getByRole('status')).toHaveTextContent('nothing will reach the folder')
    expect(screen.getByRole('button', { name: 'Take a photo' })).toBeDisabled()
  })

  it('waits for a folder, which Choose fills', async () => {
    server({ choose: '/path/to/Session/Capture' })
    const user = userEvent.setup()
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Start' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Choose…' }))
    expect(folder()).toHaveValue('/path/to/Session/Capture')
    expect(screen.getByRole('button', { name: 'Start' })).toBeEnabled()
  })

  it('shows why Choose does not work where there is no folder dialog', async () => {
    server()
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Choose…' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('the folder dialog is on macOS only')
  })

  it('is offered on macOS only', async () => {
    server({ available: false })
    render(<App />)
    expect(await screen.findByText('Tethered shooting works on macOS only.')).toBeInTheDocument()
  })

  it('hides the link where tethering is not offered', async () => {
    server({ available: false })
    window.location.hash = '#token=secret'
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Shoot tethered' })).not.toBeInTheDocument()
  })

  it('goes back to the installer and comes in from its first step', async () => {
    server()
    window.location.hash = '#token=secret'
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Shoot tethered' }))
    expect(await screen.findByLabelText('Folder for the photos')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Back to the installer' }))
    expect(screen.getByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  })
})
