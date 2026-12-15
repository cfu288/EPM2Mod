import { describe, expect, it } from 'vitest'
import { alarming, detail, initialWebcam, plain, reduceWebcam, running, sentence, type WebcamState } from './webcamFlow'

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
