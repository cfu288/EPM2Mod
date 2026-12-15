import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'

/** A fake `epm2mod serve` with a webcam: Start makes it stream, Stop stops it; `status` can be set by a test. */
function server(first = 'idle', error = '', viewers = 0) {
  const sent: unknown[] = []
  let status = first
  const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/cards') return reply([])
      if (path === '/api/job') return reply(null)
      if (path === '/api/webcam') {
        if (init?.method === 'POST') {
          const body = JSON.parse(init.body as string) as { action: string }
          sent.push(body)
          status = body.action === 'start' ? 'streaming' : 'stopped'
        }
        return reply({
          status,
          error,
          fps: status === 'streaming' ? 29.9 : 0,
          viewers: status === 'streaming' ? viewers : 0,
          width: 1280,
          address: 'http://127.0.0.1:8484',
          problem: error.startsWith('this camera runs') ? 'firmware' : '',
          firmware: { need: '2027.02.04', installer: true },
        })
      }
      return Promise.resolve(new Response('{"error":"no such call"}', { status: 404 }))
    }),
  )
  return sent
}

beforeEach(() => {
  window.location.hash = '#token=secret'
})
afterEach(() => {
  vi.unstubAllGlobals()
})

it('starts the webcam from the first screen, shows it live, and stops it', async () => {
  const sent = server()
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  expect(screen.getByRole('status')).toHaveTextContent('Not started')
  await user.click(screen.getByRole('radio', { name: /Small/ }))
  await user.click(screen.getByRole('button', { name: 'Start' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Live')
  })
  expect(screen.getByRole('img', { name: 'What the camera sees' })).toBeInTheDocument()
  expect(screen.getByText('http://127.0.0.1:8484/stream.mjpg')).toBeInTheDocument()
  expect(screen.getByText('http://127.0.0.1:8484/')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Back to the installer' })).toBeDisabled()
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  await waitFor(() => {
    expect(screen.getByRole('button', { name: 'Start' })).toBeEnabled()
  })
  expect(sent).toEqual([
    { action: 'start', width: 640 },
    { action: 'stop', width: 640 },
  ])
})

it('says Copied on the last copied address only, and keeps the address once OBS receives the picture', async () => {
  server('streaming')
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  await user.click(await screen.findByText('OBS still shows black after 10 seconds?'))
  const [first, last] = screen.getAllByRole('button', { name: 'Copy' }) as [HTMLElement, HTMLElement]
  await user.click(first)
  expect(first).toHaveTextContent('Copied')
  await user.click(last)
  expect(last).toHaveTextContent('Copied')
  expect(first).toHaveTextContent('Copy')
  unmount()
  server('streaming', '', 1)
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  expect(await screen.findByText('OBS shows the picture.')).toBeInTheDocument()
  expect(screen.getByText('http://127.0.0.1:8484/stream.mjpg')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Cop/ })).toBeInTheDocument()
})

it('says when the cable is out, and what the server says went wrong', async () => {
  server('waiting')
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('The camera stopped answering')
  })
  unmount()
  server('error', 'Put a card in the camera that has free space.')
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Put a card in the camera')
  })
})

it('names the build to flash when the camera has another firmware', async () => {
  server(
    'error',
    'this camera runs EPM2Mod 2027.01.23, which has no webcam: flash the EPM2Mod build webcam-2 (its Firmware screen reads Body : 1.6  EPM2Mod 2027.02.04), then plug the camera in again',
  )
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('flash the EPM2Mod build webcam-2')
  })
})

it('offers no webcam where the camera cannot be used', async () => {
  server('unavailable', 'this folder cannot drive a camera over USB')
  render(<App />)
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  })
  expect(screen.queryByRole('button', { name: 'Use the camera as a webcam' })).toBeNull()
})

it("X4, X5, X7, X8, X12, X17, X18: the entry and the steps before Start, in the camera's words", async () => {
  server()
  const user = userEvent.setup()
  render(<App />)
  const entry = await screen.findByRole('button', { name: 'Use the camera as a webcam' })
  expect(entry.parentElement?.textContent ?? '').not.toMatch(/developer|build|release/i)
  await user.click(entry)
  await screen.findByText(/needs EPM2Mod 2027\.02\.04/)
  const page = document.body.textContent
  expect(page).toContain('needs EPM2Mod 2027.02.04')
  expect(page).toContain('MENU, Setup Menu, Firmware')
  expect(page).toContain('does not charge over USB')
  expect(page).toMatch(
    /Switch the camera off\. Plug its USB cable straight into this Mac, not into a hub or dock\. Switch the camera on\./,
  )
  expect(page).toMatch(/USB screen, press up or down on the arrow pad to choose MTP, then press OK/)
  expect(page).toContain('MENU, Custom Menu, tab U, USB Mode, Auto')
  expect(page).toContain('Menu Display, Custom Menu Display, On')
  expect(page).toContain('If you chose Storage by mistake, unplug the cable')
  expect(page).not.toMatch(/Zoom|Meet|Virtual Camera/)
})

it("X5: a camera without the webcam firmware gets a button to this installer's firmware", async () => {
  server(
    'error',
    'this camera runs EPM2Mod 2026.11.20, which has no webcam: write EPM2Mod 2027.02.04 to the card with this installer, update the camera from the card as its steps show, then plug the camera in again',
  )
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  await user.click(await screen.findByRole('button', { name: 'Write the webcam firmware to the card' }))
  expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
})

it('switches the camera for calls on through the approval, and opens System Settings', async () => {
  const sent: unknown[] = []
  let device = 'off'
  const reply = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/cards') return reply([])
      if (path === '/api/job') return reply(null)
      if (path === '/api/webcam') return reply({ status: 'idle', error: '', fps: 0, address: 'http://127.0.0.1:8484' })
      if (path === '/api/camera-device') {
        if (init?.method === 'POST') {
          const body = JSON.parse(init.body as string) as { action: string }
          sent.push(body)
          if (body.action === 'on') device = 'waiting'
          if (body.action === 'off') device = 'off'
          return reply({ status: device, error: '', macos: 15 }, 202)
        }
        return reply({ status: device, error: '', macos: 15 })
      }
      return Promise.resolve(new Response('{"error":"no such call"}', { status: 404 }))
    }),
  )
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  const toggle = await screen.findByRole('switch', { name: 'Use in Zoom, Meet and FaceTime' })
  expect(toggle).not.toBeChecked()
  expect(screen.queryByText(/Start Virtual Camera/)).toBeNull() // the OBS way to Zoom is not needed
  await user.click(toggle)
  expect(await screen.findByText('Allow the camera on your Mac:')).toBeVisible()
  expect(screen.getByText(/Scroll down to Camera Extensions/)).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Open System Settings' }))
  device = 'on'
  expect(await screen.findByText('On. If a call app is open, make it see the camera:')).toBeVisible()
  await user.click(screen.getByRole('switch', { name: 'Use in Zoom, Meet and FaceTime' }))
  await waitFor(() => {
    expect(screen.getByRole('switch', { name: 'Use in Zoom, Meet and FaceTime' })).not.toBeChecked()
  })
  expect(sent).toEqual([{ action: 'on' }, { action: 'settings' }, { action: 'off' }])
})
