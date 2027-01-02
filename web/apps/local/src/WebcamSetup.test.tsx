import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'

/** Third-party app names, which no screen shows (A6). */
const APPS = /Zoom|\bMeet\b|FaceTime|OBS|Teams|Skype|Webex/

interface Fake {
  sent: unknown[]
  check: { status: string; error: string; problem: string }
  device: string
  menubar: string
  quits: number
  /** macOS refuses the next removal with this line. */
  refusal?: string
  error?: string
  /** An E-PM2 in MTP is on the bus; the server clears its check when it leaves (serve.App.webcam_state). */
  camera?: boolean
}

/** A fake `epm2mod serve` on a Mac: the camera check answers `answer`, the switch goes through the approval. */
function server(opts: { device?: string; menubar?: string; answer?: Fake['check'] } = {}): Fake {
  const fake: Fake = {
    sent: [],
    check: { status: '', error: '', problem: '' },
    device: opts.device ?? 'off',
    menubar: opts.menubar ?? 'off',
    quits: 0,
  }
  const reply = (value: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(value), { status }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      const body =
        init?.method === 'POST' ? (JSON.parse((init.body as string | undefined) ?? '{}') as { action?: string }) : null
      if (body && path !== '/api/make') fake.sent.push({ path, ...body })
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/cards') return reply([])
      if (path === '/api/job') return reply(null)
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
      if (path === '/api/quit') {
        fake.quits += 1
        return reply({ ok: true })
      }
      if (path === '/api/webcam') {
        if (body?.action === 'check') fake.check = opts.answer ?? { status: 'ok', error: '', problem: '' }
        if (fake.camera === false && fake.check.status === 'ok') fake.check = { status: '', error: '', problem: '' }
        return reply({
          camera: fake.camera,
          status: 'idle',
          error: '',
          check: fake.check,
          firmware: { need: '2027.02.15', installer: true },
        })
      }
      if (path === '/api/camera-device') {
        if (body?.action === 'on') fake.device = fake.device === 'update' ? 'on' : 'waiting'
        if (body?.action === 'menubar-on') fake.menubar = 'on'
        if (body?.action === 'remove') {
          ;[fake.device, fake.menubar, fake.error] = [fake.refusal ? 'error' : 'off', 'off', fake.refusal]
          fake.refusal = undefined
        }
        return reply({ status: fake.device, error: fake.error ?? '', macos: 15, menubar: fake.menubar })
      }
      return reply({ error: 'no such call' }, 404)
    }),
  )
  return fake
}

beforeEach(() => {
  window.location.hash = '#token=secret'
})
afterEach(() => {
  vi.unstubAllGlobals()
})

it('A1, A6: the chooser offers Set up webcam and tethering, with its firmware need, and no screen names an app', async () => {
  server()
  render(<App />)
  const card = await screen.findByRole('button', { name: /^Set up webcam and tethering/ })
  expect(card).toHaveTextContent('Requires EPM2Mod firmware on the camera.')
  expect(screen.queryByRole('button', { name: 'Remove webcam and tethering' })).toBeNull()
  await userEvent.setup().click(card)
  expect(await screen.findByRole('heading', { name: 'Set up webcam and tethering' })).toHaveFocus()
  await waitFor(() => {
    expect(document.title).toBe('EPM2Mod Set up webcam and tethering')
  })
  expect(document.body.textContent).not.toMatch(APPS)
  // A1: the webcam's controls are gone from the page
  for (const name of ['Start', 'Stop', 'Settings']) expect(screen.queryByRole('button', { name })).toBeNull()
  expect(screen.queryByRole('img')).toBeNull()
  expect(document.body.textContent).not.toMatch(/127\.0\.0\.1|stream address/i)
})

it('A2 to A4: check the camera, turn on the menu bar app, allow the camera, then the done screen', async () => {
  const fake = server()
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }))
  expect(await screen.findByRole('status')).toHaveTextContent('Connect your camera to this Mac.')
  expect(screen.getByText(/select MTP and press OK/)).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Check the camera' }))
  await user.click(await screen.findByRole('button', { name: 'Turn on the menu bar app' }, { timeout: 3000 }))
  await waitFor(
    () => {
      expect(screen.getByRole('status')).toHaveTextContent('Allow the camera EPM2Mod E-PM2 for your video apps.')
    },
    { timeout: 3000 },
  )
  await user.click(screen.getByRole('button', { name: 'Allow the camera' }))
  expect(await screen.findByText('Allow the camera EPM2Mod E-PM2 on your Mac.')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Open System Settings' }))
  fake.device = 'on'
  expect(
    await screen.findByText(
      'Use the webcam and tethering from the camera icon in the menu bar.',
      {},
      { timeout: 3000 },
    ),
  ).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Webcam and tethering are set up' })).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Home' }))
  expect(await screen.findByRole('heading', { name: 'What do you want to do?' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Remove webcam and tethering' })).toBeVisible()
  expect(fake.sent).toEqual([
    { path: '/api/webcam', action: 'check' },
    { path: '/api/camera-device', action: 'menubar-on' },
    { path: '/api/camera-device', action: 'on' },
    { path: '/api/camera-device', action: 'settings' },
  ])
})

it('A3: an allowed camera goes from the check straight to the menu bar app', async () => {
  server({ device: 'on' })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }))
  await user.click(await screen.findByRole('button', { name: 'Check the camera' }))
  expect(await screen.findByRole('button', { name: 'Turn on the menu bar app' }, { timeout: 3000 })).toBeVisible()
  expect(screen.getByRole('list', { name: 'Setup steps' })).toHaveTextContent(
    '✓ Connect the camera2. Turn on the menu bar app3. Allow the camera',
  )
})

it("A2: a camera without the webcam firmware goes to the installer's firmware step and back", async () => {
  const fake = server({
    answer: {
      status: 'error',
      error: "this camera runs Olympus's firmware, which has no webcam: x",
      problem: 'firmware',
    },
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }))
  await user.click(await screen.findByRole('button', { name: 'Check the camera' }))
  await waitFor(
    () => {
      expect(screen.getByRole('status')).toHaveTextContent(
        'This camera needs the webcam firmware: EPM2Mod 2027.02.15 or later.',
      )
    },
    { timeout: 3000 },
  )
  await user.click(screen.getByRole('button', { name: 'Install the firmware first' }))
  expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  await user.click(screen.getByRole('radio', { name: /Download a zip/ }))
  await user.click(screen.getByRole('button', { name: 'Next' }))
  await user.click(screen.getByRole('radio', { name: /Olympus original/ }))
  await user.click(screen.getByRole('button', { name: 'Next' }))
  await user.click(await screen.findByRole('button', { name: 'Back to the setup' }))
  expect(await screen.findByRole('heading', { name: 'Set up webcam and tethering' })).toBeInTheDocument()
  expect(fake.quits).toBe(0)
})

it('A2: no camera shows the cause, the connect steps and Check again', async () => {
  server({
    answer: {
      status: 'error',
      error: 'no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP on its USB screen',
      problem: 'no-camera',
    },
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }))
  await user.click(await screen.findByRole('button', { name: 'Check the camera' }))
  await waitFor(
    () => {
      expect(screen.getByRole('status')).toHaveTextContent('No Olympus camera in USB mode MTP.')
    },
    { timeout: 3000 },
  )
  expect(screen.getByRole('button', { name: 'Check again' })).toBeVisible()
  expect(screen.getByText(/select MTP and press OK/)).toBeVisible()
  expect(screen.getByText(/EPM2Mod Camera Helper access files on a removable volume, select Allow/)).toBeVisible()
})

it('A5: once set up, the card says so and Remove webcam and tethering takes it back to Set up webcam and tethering', async () => {
  const fake = server({ device: 'on', menubar: 'on' })
  const user = userEvent.setup()
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Webcam and tethering are set up' })).toBeVisible()
  expect(screen.getByText(/icon in the menu bar/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /^Set up webcam and tethering/ })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Remove webcam and tethering' }))
  expect(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }, { timeout: 3000 })).toBeVisible()
  expect(screen.getByText(/Webcam and tethering have been removed/)).toBeVisible()
  expect(fake.sent).toEqual([{ path: '/api/camera-device', action: 'remove' }])
})

it('a refused removal says so under the webcam card, with Try again, and never as a missing camera', async () => {
  const fake = server({ device: 'on', menubar: 'on' })
  fake.refusal = 'failed: x (OSSystemExtensionError 4)'
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Remove webcam and tethering' }))
  const said = await screen.findByText(/^Your Mac did not remove the webcam \(macOS error 4\)/, {}, { timeout: 3000 })
  expect(said.compareDocumentPosition(screen.getByText(/^Help:/)) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  expect(document.body.textContent).not.toMatch(/did not find/)
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText(/Webcam and tethering have been removed/, {}, { timeout: 3000 })).toBeVisible()
})

it('offers no webcam where the camera cannot be used', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string) => {
      const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
      if (path === '/api/webcam') return reply({ status: 'unavailable', error: 'x' })
      if (path === '/api/cards') return reply([])
      if (path === '/api/build') return reply({ name: 'b', what: 'w', sha256: null })
      if (path === '/api/job') return reply(null)
      return Promise.resolve(new Response('{"error":"no such call"}', { status: 404 }))
    }),
  )
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /webcam/ })).toBeNull()
})

it('the camera leaves mid-setup: step 1 comes back; it comes back: checked by itself, and the setup moves on', async () => {
  const fake = server()
  fake.camera = true
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }))
  // connected: the page checks the camera without a press
  expect(await screen.findByRole('button', { name: 'Turn on the menu bar app' }, { timeout: 3000 })).toBeVisible()
  expect(screen.getByText('Step 1 is complete: the camera is connected and has the webcam firmware.')).toBeVisible()
  fake.camera = false
  expect(await screen.findByRole('button', { name: 'Check the camera' }, { timeout: 3000 })).toBeVisible()
  expect(screen.getByRole('listitem', { current: 'step' })).toHaveTextContent('1. Connect the camera')
  fake.camera = true
  expect(await screen.findByRole('button', { name: 'Turn on the menu bar app' }, { timeout: 3000 })).toBeVisible()
})

it('a set-up webcam whose menu bar app stopped: the card and the menu offer to start it', async () => {
  const fake = server({ device: 'on', menubar: 'stopped' })
  const user = userEvent.setup()
  render(<App />)
  expect(await screen.findByText('The menu bar app is not running.')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Start the menu bar app' }))
  expect(await screen.findByText(/icon in the menu bar/, {}, { timeout: 3000 })).toBeVisible()
  expect(fake.sent).toEqual([{ path: '/api/camera-device', action: 'menubar-on' }])
})

it('the ☰ menu offers Start the menu bar app while it is not running', async () => {
  server({ device: 'on', menubar: 'stopped' })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /^Install or update firmware/ }))
  await user.click(screen.getByRole('button', { name: 'Menu' }))
  expect(screen.getByRole('menuitem', { name: 'Start the menu bar app' })).toBeVisible()
})

it("an earlier build's camera: the card says so and Update the camera replaces it", async () => {
  const fake = server({ device: 'update', menubar: 'on' })
  const user = userEvent.setup()
  render(<App />)
  expect(await screen.findByText('This Mac still uses the camera from an earlier copy of EPM2Mod.')).toBeVisible()
  expect(screen.queryByText(/did not find the webcam/)).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Update the webcam' }))
  expect(await screen.findByText(/icon in the menu bar/, {}, { timeout: 3000 })).toBeVisible()
  expect(fake.sent).toEqual([{ path: '/api/camera-device', action: 'on' }])
})
