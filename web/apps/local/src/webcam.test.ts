import { describe, expect, it } from 'vitest'
import { initialWebcam, plain, reduceWebcam, running, sentence, type WebcamState } from './webcam'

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
    expect(sentence(s)).toContain('plug it in again')
    s = reduceWebcam(s, { type: 'server', status: 'streaming', error: '', fps: 30 })
    expect(s.status).toBe('streaming')
  })

  it('shows the error sentence and can start again', () => {
    const s = reduceWebcam(initialWebcam, { type: 'server', status: 'error', error: 'put a card in', fps: 0 })
    expect(sentence(s)).toBe('Problem: Put a card in. Then select Start.')
    expect(reduceWebcam(s, { type: 'start' }).status).toBe('starting')
  })

  it('keeps the size while it runs, and never starts when unavailable', () => {
    expect(reduceWebcam(at({ status: 'streaming' }), { type: 'width', width: 640 }).width).toBe(1280)
    expect(reduceWebcam(initialWebcam, { type: 'width', width: 640 }).width).toBe(640)
    expect(reduceWebcam(at({ status: 'unavailable' }), { type: 'start' }).status).toBe('unavailable')
  })
})

it("drops the camera's raw values from an error", () => {
  expect(plain('no recording (media state 0x1001): put a card in the camera')).toBe(
    'No recording: put a card in the camera.',
  )
})
