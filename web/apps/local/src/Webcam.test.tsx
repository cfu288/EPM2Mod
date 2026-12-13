import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from './App'

/** A fake `epm2mod serve` with a webcam: Start makes it stream, Stop stops it; `status` can be set by a test. */
function server(first = 'idle', error = '') {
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
          width: 1280,
          address: 'http://127.0.0.1:8484',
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

it('says when the cable is out, and what the server says went wrong', async () => {
  server('waiting')
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Use the camera as a webcam' }))
  await waitFor(() => {
    expect(screen.getByRole('status')).toHaveTextContent('The camera is unplugged')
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
