import { describe, expect, it } from 'vitest'
import {
  alarming,
  detail,
  deviceBusy,
  deviceProblem,
  deviceChecked,
  deviceSentence,
  hasDevice,
  initialWebcam,
  plain,
  reduceWebcam,
  running,
  sentence,
  type WebcamState,
} from './webcamFlow'

const at = (patch: Partial<WebcamState>): WebcamState => ({ ...initialWebcam, ...patch })

describe('the Webcam screen', () => {
  it('goes idle, starting, streaming, stopping, stopped', () => {
    let s = reduceWebcam(initialWebcam, { type: 'start' })
    expect(s.status).toBe('starting')
    s = reduceWebcam(s, { type: 'server', status: 'idle', error: '', fps: 0 })
    expect(s.status).toBe('starting') // the server has not seen the start yet
    s = reduceWebcam(s, { type: 'server', status: 'streaming', error: '', fps: 29.9 })
    expect(sentence(s)).toContain('OBS does not show the picture yet')
    s = reduceWebcam(s, { type: 'server', status: 'streaming', error: '', fps: 29.9, viewers: 1 })
    expect(sentence(s)).toContain('OBS is receiving the picture')
    s = reduceWebcam(s, { type: 'stop' })
    expect(s.status).toBe('stopping')
    s = reduceWebcam(s, { type: 'server', status: 'stopped', error: '', fps: 0 })
    expect(running(s)).toBe(false)
  })

  it('says what to do when the cable comes out, and comes back by itself', () => {
    let s = reduceWebcam(at({ status: 'streaming' }), { type: 'server', status: 'waiting', error: '', fps: 0 })
    expect(sentence(s)).toContain('plug the cable straight into this Mac')
    s = reduceWebcam(s, { type: 'server', status: 'streaming', error: '', fps: 30 })
    expect(s.status).toBe('streaming')
  })

  it('shows the error sentence and can start again', () => {
    const s = reduceWebcam(initialWebcam, { type: 'server', status: 'error', error: 'put a card in', fps: 0 })
    expect(sentence(s)).toBe('Problem: Put a card in. Then select Start.')
    expect(reduceWebcam(s, { type: 'start' }).status).toBe('starting')
  })

  it('keeps the size while it runs, and never starts when unavailable', () => {
    expect(reduceWebcam(at({ status: 'streaming' }), { type: 'width', width: 640 }).width).toBe(1920)
    expect(reduceWebcam(initialWebcam, { type: 'width', width: 640 }).width).toBe(640)
    expect(reduceWebcam(at({ status: 'unavailable' }), { type: 'start' }).status).toBe('unavailable')
  })
})

it("drops the camera's raw values from an error", () => {
  expect(plain('no recording (media state 0x1001): put a card in the camera')).toBe(
    'No recording: put a card in the camera.',
  )
})

describe('the switch of the camera for calls', () => {
  const device = (status: WebcamState['device']['status'], macos = 15, error = '') =>
    ({ type: 'device', status, error, macos }) as const

  it('is hidden on a computer without it, and the OBS way stays', () => {
    const s = reduceWebcam(initialWebcam, device('unavailable', 0))
    expect(hasDevice(s)).toBe(false)
    expect(sentence(reduceWebcam(s, { type: 'server', status: 'streaming', error: '', fps: 30 }))).toContain(
      'do step 3',
    )
  })

  it('goes off, turning on, waiting, on; a late "off" does not undo the press', () => {
    let s = reduceWebcam(initialWebcam, device('off'))
    expect(deviceChecked(s)).toBe(false)
    s = reduceWebcam(s, { type: 'deviceTurn', on: true })
    expect(s.device.status).toBe('turning-on')
    s = reduceWebcam(s, device('off')) // a poll sent before the press
    expect(s.device.status).toBe('turning-on')
    s = reduceWebcam(s, device('turning-on'))
    s = reduceWebcam(s, device('waiting'))
    expect(deviceSentence(s)).toBe('Allow the camera on your Mac:')
    expect(deviceChecked(s)).toBe(true)
    s = reduceWebcam(s, device('on'))
    expect(deviceSentence(s)).toBe('On. If a call app is open, make it see the camera:')
  })

  it('once the server has the request, its answer counts, even a failure back to off', () => {
    let s = reduceWebcam(reduceWebcam(initialWebcam, device('off')), { type: 'deviceTurn', on: true })
    s = reduceWebcam(s, device('turning-on'))
    s = reduceWebcam(s, device('off'))
    expect(s.device.status).toBe('off')
  })

  it('turns off, and shows a refusal with a way to try again', () => {
    let s = reduceWebcam(reduceWebcam(initialWebcam, device('on')), { type: 'deviceTurn', on: false })
    expect(s.device.status).toBe('turning-off')
    expect(deviceBusy(s)).toBe(true)
    s = reduceWebcam(s, { type: 'deviceFailed', error: 'failed: no (OSSystemExtensionError 8)' })
    expect(deviceSentence(s)).toBe('Problem: Your Mac did not accept this copy of EPM2Mod. Get a new copy:')
    expect(reduceWebcam(s, { type: 'deviceTurn', on: true }).device.status).toBe('turning-on')
  })

  it('asks to move the app first, and the switch cannot be pressed then', () => {
    const s = reduceWebcam(initialWebcam, device('move'))
    expect(deviceSentence(s)).toContain('Applications folder')
    expect(reduceWebcam(s, { type: 'deviceTurn', on: true }).device.status).toBe('move')
  })

  it('names who receives the picture', () => {
    const live = reduceWebcam(initialWebcam, device('on'))
    const at2 = (calls: number, viewers: number) =>
      sentence(reduceWebcam(live, { type: 'server', status: 'streaming', error: '', fps: 30, calls, viewers }))
    expect(at2(1, 0)).toBe('Live. Your call is receiving the picture. When you are done, select Stop.')
    expect(at2(1, 1)).toBe('Live. Your call and OBS are receiving the picture.')
    expect(at2(0, 0)).toBe('Live. In your call, choose EPM2Mod E-PM2 as the camera:')
  })
})

it("puts macOS's refusals in plain words with the next step", () => {
  expect(deviceProblem('failed: no (OSSystemExtensionError 13)')).toContain('needs your password')
  expect(deviceProblem('failed: x (OSSystemExtensionError 42)')).toBe(
    'The camera could not be added (macOS error 42). Restart your Mac, then check the box again.',
  )
  expect(deviceProblem('failed: the request timed out')).toBe('The request timed out. Check the box again.')
})

it('shows only the steps that are left once this copy of the app is closed', () => {
  const s = reduceWebcam(initialWebcam, { type: 'closed', kind: 'replace' })
  expect(s.closed).toBe('replace')
})
describe('the end-to-end criteria (DESIGN.md section 13)', () => {
  it('X16: the stopped state says the settings are back and the camera may be unplugged', () => {
    expect(sentence(at({ status: 'stopped' }))).toMatch(/settings are back.*unplug it now/)
  })
  it('X22: a camera that stops answering names the battery as well as the cable', () => {
    expect(sentence(at({ status: 'waiting' }))).toMatch(/cable came out, or its battery is empty/)
  })
  it('X9, X15: the live state names the dark screen and what a closed tab does, and no untested photo path', () => {
    const text = detail(at({ status: 'streaming' }))
    expect(text).toContain('screen stays dark')
    expect(text).not.toMatch(/shutter|pauses/)
    expect(text).toMatch(/close this tab first, the webcam keeps running.*select Stop/)
  })
  it('X5, X24: a firmware problem gets no "Then select Start", other problems get one', () => {
    expect(sentence(at({ status: 'error', problem: 'firmware', error: 'this camera runs X: write it' }))).not.toContain(
      'Then select Start',
    )
    expect(sentence(at({ status: 'error', error: 'put a card in' }))).toContain('Then select Start')
  })
  it('X24: the helper notes and raw values never reach the page', () => {
    expect(plain("no camera: plug it in (ImageCaptureCore sees cameras only in the user's login session)")).toBe(
      'No camera: plug it in.',
    )
  })
  it('the heat warning is shown while the stream goes on', () => {
    const s = reduceWebcam(at({ status: 'streaming' }), {
      type: 'server',
      status: 'streaming',
      error: '',
      fps: 30,
      warning: true,
    })
    expect(alarming(s)).toBe(true)
    expect(detail(s)).toContain('heat warning is on. The webcam keeps running')
  })
})
