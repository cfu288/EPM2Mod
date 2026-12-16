import { describe, expect, it } from 'vitest'
import {
  alarming,
  deviceBusy,
  deviceChecked,
  deviceProblem,
  hasDevice,
  initialWebcam,
  line,
  plain,
  problemParts,
  reduceWebcam,
  running,
  screen,
  type Screen,
  type WebcamAction,
  type WebcamState,
} from './webcamFlow'

const at = (patch: Partial<WebcamState>, device: Partial<WebcamState['device']> = {}): WebcamState => ({
  ...initialWebcam,
  ...patch,
  device: { ...initialWebcam.device, ...device },
})
const server = (status: WebcamState['status'], more: Partial<Extract<WebcamAction, { type: 'server' }>> = {}) =>
  ({ type: 'server', status, error: '', fps: 0, ...more }) as const
const device = (status: WebcamState['device']['status'], macos = 15, error = '') =>
  ({ type: 'device', status, error, macos }) as const

describe('the screen of every state (DESIGN.md section 2)', () => {
  const cases: [string, WebcamState, Screen][] = [
    ['not on a Mac', at({ status: 'unavailable' }), 'unavailable'],
    ['closed to move', at({ closed: 'move' }, { status: 'move' }), 'closed'],
    ['old firmware', at({ status: 'error', problem: 'firmware' }, { status: 'on' }), 'firmware'],
    ['in the disk image', at({}, { status: 'move' }), 'move'],
    ['refused copy', at({}, { status: 'error', error: 'x (OSSystemExtensionError 8)' }), 'new-copy'],
    ['approval', at({}, { status: 'waiting' }), 'approve'],
    ['turning on', at({}, { status: 'turning-on' }), 'approve'],
    ['other refusal', at({}, { status: 'error', error: 'x (OSSystemExtensionError 13)' }), 'ext-problem'],
    ['extension off', at({}, { status: 'off' }), 'turn-on'],
    ['OBS only', at({ obsOnly: true }, { status: 'off' }), 'ready'],
    ['removed this visit', at({}, { status: 'off', removed: true }), 'ready'],
    ['no extension (checkout)', at({}), 'ready'],
    ['ready', at({}, { status: 'on' }), 'ready'],
    ['connecting', at({ status: 'starting' }, { status: 'on' }), 'connecting'],
    ['unplugged', at({ status: 'waiting', paused: true }, { status: 'on' }), 'unplugged'],
    ['photo', at({ status: 'streaming', paused: true, warning: true }, { status: 'on' }), 'photo'],
    ['warm', at({ status: 'streaming', warning: true }, { status: 'on' }), 'warm'],
    ['live', at({ status: 'streaming' }, { status: 'on' }), 'live'],
    ['live while the extension asks', at({ status: 'streaming' }, { status: 'waiting' }), 'live'],
    ['stopping', at({ status: 'stopping' }, { status: 'on' }), 'stopping'],
    ['stopped', at({ status: 'stopped' }, { status: 'on' }), 'stopped'],
    ['problem', at({ status: 'error', error: 'put a card in' }, { status: 'on' }), 'problem'],
  ]
  it.each(cases)('%s', (_, state, want) => {
    expect(screen(state)).toBe(want)
    expect(line(state)).not.toBe('')
  })
})

describe('the lines', () => {
  it('A3: ready, live and stopped say nothing about setup', () => {
    for (const s of [at({}, { status: 'on' }), at({ status: 'streaming' }, { status: 'on' })])
      expect(line(s)).not.toMatch(/Add|Allow|firmware/)
  })
  it('ready gives the physical order, and the next step for video apps or OBS', () => {
    expect(line(at({}, { status: 'on' }))).toBe(
      'Switch the camera off, plug it into this Mac and switch it on. On its USB screen, choose MTP and press OK. Then choose EPM2Mod E-PM2 in your video app.',
    )
    expect(line(at({ obsOnly: true }, { status: 'off' }))).toMatch(
      /Then select Start\. The stream address is under Settings\.$/,
    )
  })
  it('A5: names who receives the picture', () => {
    const live = (calls: number, viewers: number) => line(at({ status: 'streaming', calls, viewers }, { status: 'on' }))
    expect(live(1, 0)).toBe('Live in your call.')
    expect(live(0, 1)).toBe('Live in your streaming app.')
    expect(live(1, 1)).toBe('Live in your call and your streaming app.')
    expect(live(0, 0)).toBe('Live. Choose EPM2Mod E-PM2 as the camera in your video app.')
    expect(line(at({ status: 'streaming', obsOnly: true }, { status: 'off' }))).toBe(
      'Live. For a streaming app, copy the address under Settings.',
    )
  })
  it('A6: the photo line says the picture comes back by itself', () => {
    expect(line(at({ status: 'streaming', paused: true }))).toMatch(/saving a photo.*comes back by itself/)
  })
  it('A7: stopped says the settings are back, the camera may be unplugged, and a video app starts it again', () => {
    expect(line(at({ status: 'stopped' }, { status: 'on' }))).toMatch(
      /settings are as before, and you can unplug it\. A video app that chooses EPM2Mod E-PM2 starts it again\./,
    )
  })
  it('stopped by itself says no app is using the camera', () => {
    const s = reduceWebcam(initialWebcam, server('stopped', { ended: 'no app' }))
    expect(line({ ...s, device: { status: 'on', error: '', macos: 15 } })).toBe(
      "Stopped: no app is using the camera. The camera's screen and settings are as before, and you can unplug it. A video app that chooses EPM2Mod E-PM2 starts it again.",
    )
    expect(reduceWebcam(s, server('streaming')).ended).toBe('')
  })
  it('A8: a problem is the server sentence, without raw values; the firmware names the date', () => {
    expect(line(at({ status: 'error', error: 'no recording (media state 0x1001): put a card in' }))).toBe(
      'No recording.',
    )
    expect(problemParts('battery low (pwr level 0x5): the camera does not charge over USB: charge it')).toEqual([
      'Battery low.',
      'The camera does not charge over USB: charge it.',
    ])
    expect(problemParts('put a card in')).toEqual(['Put a card in.', ''])
    expect(line(at({ status: 'error', problem: 'firmware', firmware: { need: '2026.12.20', installer: true } }))).toBe(
      'This camera needs the webcam firmware: EPM2Mod 2026.12.20 or later.',
    )
    expect(alarming(at({ status: 'error', error: 'x' }))).toBe(true)
    expect(alarming(at({ status: 'waiting' }))).toBe(true)
    expect(alarming(at({ status: 'streaming' }))).toBe(false)
  })
  it('the cable line names the battery as well', () => {
    expect(line(at({ status: 'waiting' }))).toMatch(/cable and battery/)
  })
})

describe('the transitions', () => {
  it('goes idle, starting, streaming, stopping, stopped', () => {
    let s = reduceWebcam(initialWebcam, { type: 'start' })
    expect(s.status).toBe('starting')
    s = reduceWebcam(s, server('idle'))
    expect(s.status).toBe('starting') // the server has not seen the start yet
    s = reduceWebcam(s, server('streaming', { fps: 29.9, viewers: 1, calls: 1 }))
    expect([s.status, s.viewers, s.calls]).toEqual(['streaming', 1, 1])
    expect(reduceWebcam(s, { type: 'start' })).toBe(s)
    s = reduceWebcam(s, { type: 'stop' })
    expect(s.status).toBe('stopping')
    s = reduceWebcam(s, server('stopped'))
    expect(running(s)).toBe(false)
    expect(reduceWebcam(s, { type: 'stop' })).toBe(s)
  })

  it('takes a session a video app started, at its size', () => {
    const s = reduceWebcam(initialWebcam, server('streaming', { calls: 1, width: 640 }))
    expect([s.status, s.width]).toEqual(['streaming', 640])
    expect(reduceWebcam(initialWebcam, server('idle', { width: 640 })).width).toBe(1920) // only a running size
  })

  it('pauses and comes back', () => {
    let s = reduceWebcam(at({ status: 'streaming' }), server('streaming', { paused: true }))
    expect(screen(s)).toBe('photo')
    s = reduceWebcam(s, server('streaming'))
    expect(screen(s)).toBe('live')
  })

  it('goes to waiting when the cable comes out, and back by itself', () => {
    let s = reduceWebcam(at({ status: 'streaming' }), server('waiting'))
    expect(screen(s)).toBe('unplugged')
    s = reduceWebcam(s, server('streaming', { fps: 30 }))
    expect(s.status).toBe('streaming')
  })

  it('a failed call is a problem, and Try again starts', () => {
    const s = reduceWebcam(initialWebcam, { type: 'failed', error: 'EPM2Mod is not running.' })
    expect(screen(s)).toBe('problem')
    expect(reduceWebcam(s, { type: 'start' }).status).toBe('starting')
  })

  it('keeps the size while it runs, and never starts when unavailable', () => {
    expect(reduceWebcam(at({ status: 'streaming' }), { type: 'width', width: 640 }).width).toBe(1920)
    expect(reduceWebcam(initialWebcam, { type: 'width', width: 640 }).width).toBe(640)
    expect(reduceWebcam(at({ status: 'unavailable' }), { type: 'start' }).status).toBe('unavailable')
  })

  it('OBS only skips the setup step, and can be undone', () => {
    let s = reduceWebcam(at({}, { status: 'off' }), { type: 'obsOnly', on: true })
    expect(screen(s)).toBe('ready')
    s = reduceWebcam(s, { type: 'obsOnly', on: false })
    expect(screen(s)).toBe('turn-on')
  })

  it('closes this copy to move or replace it', () => {
    expect(reduceWebcam(initialWebcam, { type: 'closed', kind: 'replace' }).closed).toBe('replace')
  })
})

describe('the camera for video apps', () => {
  it('is absent on a computer without it, and the OBS way stays', () => {
    const s = reduceWebcam(initialWebcam, device('unavailable', 0))
    expect(hasDevice(s)).toBe(false)
    expect(screen(s)).toBe('ready')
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
    expect(screen(s)).toBe('approve')
    expect(deviceChecked(s)).toBe(true)
    s = reduceWebcam(s, { type: 'deviceTurn', on: true }) // Ask again
    expect(s.device.status).toBe('turning-on')
    s = reduceWebcam(s, device('on'))
    expect(screen(s)).toBe('ready')
  })

  it('once the server has the request, its answer counts, even a failure back to off', () => {
    let s = reduceWebcam(reduceWebcam(initialWebcam, device('off')), { type: 'deviceTurn', on: true })
    s = reduceWebcam(s, device('turning-on'))
    s = reduceWebcam(s, device('off'))
    expect(s.device.status).toBe('off')
  })

  it('turns off, marks it removed, and shows a refusal with a way to try again', () => {
    let s = reduceWebcam(reduceWebcam(initialWebcam, device('on')), { type: 'deviceTurn', on: false })
    expect(deviceBusy(s)).toBe(true)
    expect(reduceWebcam(s, device('off')).device.removed).toBe(true)
    s = reduceWebcam(s, { type: 'deviceFailed', error: 'failed: no (OSSystemExtensionError 13)' })
    expect(screen(s)).toBe('ext-problem')
    expect(line(s)).toContain('needs your password')
    expect(reduceWebcam(s, { type: 'deviceTurn', on: true }).device.status).toBe('turning-on')
  })

  it('cannot be pressed before the app is moved', () => {
    const s = reduceWebcam(initialWebcam, device('move'))
    expect(reduceWebcam(s, { type: 'deviceTurn', on: true }).device.status).toBe('move')
  })
})

it("puts macOS's refusals in plain words with the next step", () => {
  expect(deviceProblem('failed: x (OSSystemExtensionError 42)')).toBe(
    'The camera could not be added (macOS error 42). Restart your Mac, then select Try again.',
  )
  expect(deviceProblem('failed: the request timed out')).toBe('The request timed out. Select Try again.')
})

it("drops the camera's raw values and the helper's notes from an error", () => {
  expect(plain('no recording (media state 0x1001): put a card in the camera')).toBe(
    'No recording: put a card in the camera.',
  )
  expect(plain("no camera: plug it in (ImageCaptureCore sees cameras only in the user's login session)")).toBe(
    'No camera: plug it in.',
  )
})
