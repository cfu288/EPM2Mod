import { describe, expect, it } from 'vitest'
import { canSwitch, initialMode, reduceMode, type ModeAction } from './mode'

const run = (...actions: ModeAction[]) => actions.reduce(reduceMode, initialMode)
const here = { type: 'probe', webcamHere: true, suggest: '' } as const

describe('the app mode (C12)', () => {
  it('waits for the probe, then opens the chooser where the webcam works', () => {
    expect(initialMode.mode).toBe('loading')
    expect(canSwitch(initialMode)).toBe(false)
    expect(run(here).mode).toBe('chooser')
  })

  it('opens the installer at once where there is no webcam, with no switch (C11)', () => {
    const s = run({ type: 'probe', webcamHere: false, suggest: 'set-up' })
    expect(s.mode).toBe('firmware')
    expect(s.suggest).toBe('')
    expect(canSwitch(s)).toBe(false)
    expect(reduceMode(s, { type: 'switch' })).toBe(s)
  })

  it('keeps the suggestion and still waits for a choice (C2)', () => {
    const s = run({ type: 'probe', webcamHere: true, suggest: 'set-up' })
    expect(s.mode).toBe('chooser')
    expect(s.suggest).toBe('set-up')
  })

  it('answers a probe only once', () => {
    const s = run(here, { type: 'choose', mode: 'webcam' })
    expect(reduceMode(s, { type: 'probe', webcamHere: false, suggest: '' })).toBe(s)
  })

  it('chooses either mode from the chooser, and nothing from elsewhere', () => {
    expect(run(here, { type: 'choose', mode: 'firmware' }).mode).toBe('firmware')
    expect(run(here, { type: 'choose', mode: 'webcam' }).mode).toBe('webcam')
    const firmware = run(here, { type: 'choose', mode: 'firmware' })
    expect(reduceMode(firmware, { type: 'choose', mode: 'webcam' })).toBe(firmware)
    expect(run({ type: 'choose', mode: 'webcam' }).mode).toBe('loading')
  })

  it('switches between the modes both ways (C8)', () => {
    const webcam = run(here, { type: 'choose', mode: 'firmware' }, { type: 'switch' })
    expect(webcam.mode).toBe('webcam')
    expect(reduceMode(webcam, { type: 'switch' }).mode).toBe('firmware')
  })

  it('does not switch while locked, and switches again once unlocked (C9)', () => {
    const locked = run(here, { type: 'choose', mode: 'webcam' }, { type: 'lock', why: 'busy' })
    expect(canSwitch(locked)).toBe(false)
    expect(reduceMode(locked, { type: 'switch' })).toBe(locked)
    expect(reduceMode(locked, { type: 'firmwareForWebcam' })).toBe(locked)
    expect(reduceMode(reduceMode(locked, { type: 'lock', why: '' }), { type: 'switch' }).mode).toBe('firmware')
  })

  it('goes to the installer for the webcam firmware and back (C7)', () => {
    const firmware = run(here, { type: 'choose', mode: 'webcam' }, { type: 'firmwareForWebcam' })
    expect(firmware).toMatchObject({ mode: 'firmware', fromWebcam: true })
    expect(reduceMode(firmware, { type: 'switch' })).toMatchObject({ mode: 'webcam', fromWebcam: false })
    expect(reduceMode(firmware, { type: 'firmwareForWebcam' })).toBe(firmware)
  })

  it('does not switch from a closed app', () => {
    const closed = run(here, { type: 'choose', mode: 'webcam' }, { type: 'lock', why: 'closed' })
    expect(canSwitch(closed)).toBe(false)
    expect(reduceMode(closed, { type: 'switch' })).toBe(closed)
  })

  it('returns the same state for a lock that does not change', () => {
    const s = run(here)
    expect(reduceMode(s, { type: 'lock', why: '' })).toBe(s)
  })

  it('goes back to the chooser, set up, from the done screen', () => {
    const s = run(here, { type: 'choose', mode: 'webcam' }, { type: 'home' })
    expect([s.mode, s.suggest]).toEqual(['chooser', 'set-up'])
  })

  it('follows a removal or a setup while the chooser shows (A5)', () => {
    const s = run({ type: 'probe', webcamHere: true, suggest: 'set-up' })
    expect(reduceMode(s, { type: 'suggest', suggest: '' }).suggest).toBe('')
    expect(reduceMode(s, { type: 'suggest', suggest: 'set-up' })).toBe(s)
  })
})
