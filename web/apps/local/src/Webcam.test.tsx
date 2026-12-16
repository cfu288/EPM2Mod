import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'

let quitCount = 0
/** The calls to /api/quit since the test's server started. */
const quits = () => quitCount

/** A fake `epm2mod serve` with a webcam: Start makes it stream, Stop stops it; `status` can be set by a test. */
function server(first = 'idle', error = '', viewers = 0) {
  quitCount = 0
  const sent: unknown[] = []
  let status = first
  let width = 1280
  const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/cards') return reply([])
      if (path === '/api/job') return reply(null)
      if (path === '/api/quit') {
        quitCount += 1
        return reply({ ok: true })
      }
      if (path === '/api/make')
        return reply({
          job: 1,
          firmware: 'original',
          lines: [],
          step: 2,
          steps: 2,
          done: true,
          error: null,
          sha256: null,
          card: null,
          files: ['DCOLYMP/E1019999.BIN'],
          camera_steps: [{ id: 'copy', text: 'Copy DCOLYMP to the top of the SD card.' }],
          slots: [],
        })
      if (path === '/api/webcam') {
        if (init?.method === 'POST') {
          const body = JSON.parse(init.body as string) as { action: string; width: number }
          sent.push(body)
          width = body.width
          if (body.action !== 'size') status = body.action === 'start' ? 'streaming' : 'stopped'
        }
        return reply({
          status,
          error,
          fps: status === 'streaming' ? 29.9 : 0,
          viewers: status === 'streaming' ? viewers : 0,
          width,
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

/** Third-party app names, which no screen shows (C6). */
const APPS = /Zoom|\bMeet\b|FaceTime|OBS|Teams|Skype|Webex/

/** The buttons styled as the one primary action (A1). */
const primaries = () => screen.queryAllByRole('button').filter((b) => b.className.includes('bg-ink'))

it('W1: opening the webcam starts it, shows the picture, stops, and starts again at a new size', async () => {
  const sent = server()
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent(/^Live$/)
  })
  expect(primaries()).toHaveLength(1)
  expect(screen.getByRole('img', { name: 'What the camera sees' })).toBeInTheDocument()
  await user.click(screen.getByText('Settings'))
  expect(screen.getByText('Stop to change the size.')).toBeInTheDocument()
  expect(screen.getByText('http://127.0.0.1:8484/stream.mjpg')).toBeInTheDocument()
  expect(screen.getByText('http://127.0.0.1:8484/')).toBeInTheDocument()
  // C9: no switch while the session runs; its reason shows instead
  expect(screen.getByRole('button', { name: 'Switch to Firmware' })).toBeDisabled()
  expect(screen.getByText('Stop the webcam first')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent(/^Stopped$/)
  })
  // W2: no picture and no empty box when nothing streams
  expect(screen.queryByRole('img')).toBeNull()
  expect(document.body.textContent).not.toMatch(/No picture/)
  await user.click(screen.getByRole('radio', { name: /Small/ }))
  await user.click(screen.getByRole('button', { name: 'Start' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent(/^Live$/)
  })
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  await waitFor(() => {
    expect(screen.getByRole('button', { name: 'Start' })).toBeEnabled()
  })
  expect(sent).toEqual([
    { action: 'start', width: 1920 },
    { action: 'stop', width: 1920 },
    { action: 'size', width: 640 },
    { action: 'start', width: 640 },
    { action: 'stop', width: 640 },
  ])
})

it('A9: Settings holds both stream addresses, and Copied shows on the last one copied only', async () => {
  server('streaming')
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  await user.click(await screen.findByText('Settings'))
  const [first, last] = screen.getAllByRole('button', { name: 'Copy' }) as [HTMLElement, HTMLElement]
  await user.click(first)
  expect(first).toHaveTextContent('Copied')
  await user.click(last)
  expect(last).toHaveTextContent('Copied')
  expect(first).toHaveTextContent('Copy')
})

it('A8: a problem is one line, one action and a Help link to the guide', async () => {
  server('waiting')
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Camera disconnected: check its cable and battery')
  })
  expect(screen.getByRole('link', { name: 'More help with this' })).toHaveAttribute(
    'href',
    'https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/webcam.md#if-something-is-wrong',
  )
  unmount()
  server('error', 'Put a card in the camera that has free space.')
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Put a card in the camera')
  })
  expect(primaries().map((b) => b.textContent)).toEqual(['Try again'])
  expect(screen.getByRole('link', { name: 'Help' })).toHaveAttribute(
    'href',
    'https://github.com/cfu288/EPM2Mod/blob/main/docs/guide/webcam.md',
  )
})

it('offers no webcam where the camera cannot be used', async () => {
  server('unavailable', 'this folder cannot drive a camera over USB')
  render(<App />)
  await waitFor(() => {
    expect(screen.getByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  })
  expect(screen.queryByRole('button', { name: /^Use as a webcam/ })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Switch to/ })).toBeNull()
})

it('C1, C5, C6: the chooser comes first, the webcam mode is only the webcam, and no app is named', async () => {
  server()
  const user = userEvent.setup()
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'What do you want to do?' })).toBeInTheDocument()
  expect(screen.getAllByRole('button')).toHaveLength(2)
  await waitFor(() => {
    expect(document.title).toBe('EPM2Mod')
  })
  expect(screen.queryByRole('heading', { name: 'Where to put the files' })).toBeNull()
  const entry = screen.getByRole('button', { name: /^Use as a webcam/ })
  expect(entry.textContent).not.toMatch(/developer|build|release/i)
  await user.click(entry)
  await screen.findByRole('heading', { name: 'Webcam' })
  expect(screen.getByRole('heading', { name: 'Webcam' })).toHaveFocus()
  await waitFor(() => {
    expect(document.title).toBe('EPM2Mod Webcam')
  })
  expect(document.body.textContent).not.toMatch(/installer/i)
  expect(document.body.textContent).not.toMatch(APPS)
  await user.click(screen.getByText('Settings'))
  expect(document.body.textContent).not.toMatch(APPS)
  // the guide holds the menu paths; the screen holds controls
  expect(document.body.textContent).not.toMatch(/Custom Menu|Setup Menu|Auto-Configuration Wizard/)
  expect(document.querySelectorAll('main ol')).toHaveLength(0)
})

it('C3, C8, C10: the header switches modes in one click, and the installer keeps its step', async () => {
  server()
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Install or update firmware/ }))
  expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toHaveFocus()
  await waitFor(() => {
    expect(document.title).toBe('EPM2Mod Firmware')
  })
  expect(screen.getByRole('main').textContent).not.toMatch(/webcam/i)
  expect(document.body.textContent).not.toMatch(APPS)
  await user.click(screen.getByRole('radio', { name: /Download a zip/ }))
  await user.click(screen.getByRole('button', { name: 'Next' }))
  expect(screen.getByRole('heading', { name: 'Choose what to install' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Switch to Webcam' }))
  expect(await screen.findByRole('heading', { name: 'Webcam' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Choose what to install' })).toBeNull()
  // the webcam started by itself: the switch back waits for Stop (C9)
  await user.click(await screen.findByRole('button', { name: 'Stop' }))
  await waitFor(() => {
    expect(screen.getByRole('button', { name: 'Switch to Firmware' })).toBeEnabled()
  })
  await user.click(screen.getByRole('button', { name: 'Switch to Firmware' }))
  expect(await screen.findByRole('heading', { name: 'Choose what to install' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Webcam' })).toBeNull()
})

it('C2: suggests the webcam when the camera is added to video apps, and still waits for a choice', async () => {
  const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string) => {
      if (path === '/api/webcam') return reply({ status: 'idle', error: '', fps: 0, address: 'http://127.0.0.1:8484' })
      if (path === '/api/camera-device') return reply({ status: 'on', error: '', macos: 15 })
      return Promise.resolve(new Response('{"error":"no such call"}', { status: 404 }))
    }),
  )
  render(<App />)
  expect(await screen.findByRole('button', { name: /^Use as a webcam/ })).toHaveTextContent('Set up on this Mac')
  expect(screen.getByRole('heading', { name: 'What do you want to do?' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Install or update firmware/ })).not.toHaveTextContent('Set up')
})

it('C2: marks the webcam Live now while a session runs', async () => {
  server('streaming')
  render(<App />)
  expect(await screen.findByRole('button', { name: /^Use as a webcam/ })).toHaveTextContent('Live now')
})

it("A2: a camera without the webcam firmware goes to the installer's firmware step and back", async () => {
  server(
    'error',
    'this camera runs EPM2Mod 2026.11.20, which has no webcam: write EPM2Mod 2027.02.04 to the card with this installer, update the camera from the card as its steps show, then plug the camera in again',
  )
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  expect(await screen.findByRole('status')).toHaveTextContent(
    'This camera needs the webcam firmware: EPM2Mod 2027.02.04 or later.',
  )
  expect(screen.queryByRole('img')).toBeNull() // a setup screen has no picture
  await user.click(screen.getByRole('button', { name: 'Install the webcam firmware' }))
  expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  await waitFor(() => {
    expect(document.title).toBe('EPM2Mod Firmware')
  })
  // C7: the Install step leads back to the webcam without quitting the app
  await user.click(screen.getByRole('radio', { name: /Download a zip/ }))
  await user.click(screen.getByRole('button', { name: 'Next' }))
  await user.click(screen.getByRole('radio', { name: /Olympus original/ }))
  await user.click(screen.getByRole('button', { name: 'Next' }))
  await user.click(await screen.findByRole('button', { name: 'Back to the webcam' }))
  expect(await screen.findByRole('heading', { name: 'Webcam' })).toBeInTheDocument()
  expect(quits()).toBe(0)
})

it('adds the camera to video apps through the approval, opens System Settings, and removes it in Settings', async () => {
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
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  expect(await screen.findByRole('status')).toHaveTextContent('Add the camera EPM2Mod E-PM2')
  expect(screen.queryByText(/Start Virtual Camera/)).toBeNull() // the OBS way to Zoom is not needed
  await user.click(screen.getByRole('button', { name: 'Add to video apps' }))
  expect(await screen.findByText('Allow the camera EPM2Mod E-PM2 on your Mac.')).toBeVisible()
  expect(screen.getByText(/Camera Extensions line/)).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Open System Settings' }))
  device = 'on'
  // W1: once set up, the webcam starts by itself; Stop leaves it stopped
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Connecting…')
  })
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent(/^Ready$/)
  })
  expect(screen.getByText('In your video app, choose the camera EPM2Mod E‑PM2.')).toBeVisible()
  await user.click(screen.getByText('Settings'))
  await user.click(screen.getByRole('switch', { name: 'Use in video apps' }))
  await waitFor(() => {
    expect(screen.getByRole('switch', { name: 'Use in video apps' })).not.toBeChecked()
  })
  expect(await screen.findByText(/Removed\. Quit your video app/)).toBeVisible()
  expect(sent).toEqual([{ action: 'on' }, { action: 'settings' }, { action: 'off' }])
})

it('Use the stream address only skips the setup, and is kept', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string) => {
      const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/cards') return reply([])
      if (path === '/api/job') return reply(null)
      if (path === '/api/webcam') return reply({ status: 'idle', error: '', fps: 0, address: 'http://127.0.0.1:8484' })
      if (path === '/api/camera-device') return reply({ status: 'off', error: '', macos: 15 })
      return Promise.resolve(new Response('{"error":"no such call"}', { status: 404 }))
    }),
  )
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  await user.click(await screen.findByRole('button', { name: 'Use the stream address only' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Connecting…')
  })
  unmount()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Use as a webcam/ }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('Connecting…')
  })
  expect(screen.queryByRole('button', { name: 'Add to video apps' })).toBeNull()
  localStorage.clear()
})
