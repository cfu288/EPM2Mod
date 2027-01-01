import { describe, expect, it } from 'vitest'
import { canLeave, canGoHome, hasMenu, initialMode, reduceMode, tools, type ModeAction } from './mode'

const run = (...actions: ModeAction[]) => actions.reduce(reduceMode, initialMode)
const here = { type: 'probe', webcamHere: true, suggest: '' } as const

describe('the app mode (K13)', () => {
  it('waits for the probe, then opens the chooser where the webcam works', () => {
    expect(initialMode.mode).toBe('loading')
    expect(hasMenu(initialMode)).toBe(false)
    expect(run(here).mode).toBe('chooser')
    expect(hasMenu(run(here))).toBe(false)
  })

  it('opens the installer at once where there is no webcam, with a menu but no Home', () => {
    const s = run({ type: 'probe', webcamHere: false, suggest: 'set-up' })
    expect(s.mode).toBe('firmware')
    expect(s.suggest).toBe('')
    expect(tools(s)).toEqual(['firmware', 'looks'])
    expect(hasMenu(s)).toBe(true)
    expect(canGoHome(s)).toBe(false)
    expect(reduceMode(s, { type: 'home' })).toBe(s)
    expect(reduceMode(s, { type: 'open', mode: 'webcam' })).toBe(s)
  })

  it('keeps the suggestion and still waits for a choice', () => {
    const s = run({ type: 'probe', webcamHere: true, suggest: 'set-up' })
    expect(s.mode).toBe('chooser')
    expect(s.suggest).toBe('set-up')
  })

  it('answers a probe only once', () => {
    const s = run(here, { type: 'choose', mode: 'webcam' })
    expect(reduceMode(s, { type: 'probe', webcamHere: false, suggest: '' })).toBe(s)
  })

  it('chooses a listed tool from the chooser, and nothing from elsewhere', () => {
    expect(run(here, { type: 'choose', mode: 'firmware' }).mode).toBe('firmware')
    expect(run(here, { type: 'choose', mode: 'webcam' }).mode).toBe('webcam')
    const firmware = run(here, { type: 'choose', mode: 'firmware' })
    expect(reduceMode(firmware, { type: 'choose', mode: 'webcam' })).toBe(firmware)
    expect(run({ type: 'choose', mode: 'webcam' }).mode).toBe('loading')
  })

  it('lists the tools of a Mac', () => {
    expect(tools(run(here))).toEqual(['firmware', 'looks', 'webcam'])
  })

  it('opens every listed tool from every tool (K3)', () => {
    for (const from of ['firmware', 'looks', 'webcam'] as const)
      for (const to of ['firmware', 'looks', 'webcam'] as const) {
        const s = run(here, { type: 'choose', mode: from })
        const next = reduceMode(s, { type: 'open', mode: to })
        expect(next.mode).toBe(to)
        if (from === to) expect(next).toBe(s)
      }
  })

  it('opens nothing and does not go Home while writing, and does once done (K5)', () => {
    const locked = run(here, { type: 'choose', mode: 'firmware' }, { type: 'lock', why: 'busy' })
    expect(hasMenu(locked)).toBe(true)
    expect(canLeave(locked)).toBe(false)
    expect(canGoHome(locked)).toBe(false)
    expect(reduceMode(locked, { type: 'open', mode: 'webcam' })).toBe(locked)
    expect(reduceMode(locked, { type: 'home' })).toBe(locked)
    const free = reduceMode(locked, { type: 'lock', why: '' })
    expect(reduceMode(free, { type: 'open', mode: 'webcam' }).mode).toBe('webcam')
  })

  it('starts over from every tool (K6)', () => {
    for (const from of ['firmware', 'looks', 'webcam'] as const) {
      const s = run(here, { type: 'choose', mode: from }, { type: 'home' })
      expect(s.mode).toBe('chooser')
      expect(s.fromWebcam).toBe(false)
    }
    expect(reduceMode(run(here), { type: 'home' })).toEqual(run(here))
  })

  it('goes to the installer for the webcam firmware and back', () => {
    const firmware = run(here, { type: 'choose', mode: 'webcam' }, { type: 'firmwareForWebcam' })
    expect(firmware).toMatchObject({ mode: 'firmware', fromWebcam: true })
    expect(reduceMode(firmware, { type: 'open', mode: 'webcam' })).toMatchObject({ mode: 'webcam', fromWebcam: false })
    expect(reduceMode(firmware, { type: 'firmwareForWebcam' })).toBe(firmware)
    const locked = run(here, { type: 'choose', mode: 'webcam' }, { type: 'lock', why: 'busy' })
    expect(reduceMode(locked, { type: 'firmwareForWebcam' })).toBe(locked)
  })

  it('has no menu in a closed app', () => {
    const closed = run(here, { type: 'choose', mode: 'webcam' }, { type: 'lock', why: 'closed' })
    expect(hasMenu(closed)).toBe(false)
    expect(reduceMode(closed, { type: 'open', mode: 'firmware' })).toBe(closed)
    expect(reduceMode(closed, { type: 'home' })).toBe(closed)
  })

  it('returns the same state for a lock that does not change', () => {
    const s = run(here)
    expect(reduceMode(s, { type: 'lock', why: '' })).toBe(s)
  })

  it('goes back to the chooser, set up, from the done screen', () => {
    const s = run(here, { type: 'choose', mode: 'webcam' }, { type: 'setupDone' })
    expect([s.mode, s.suggest]).toEqual(['chooser', 'set-up'])
    const firmware = run(here, { type: 'choose', mode: 'firmware' })
    expect(reduceMode(firmware, { type: 'setupDone' })).toBe(firmware)
  })

  it('follows a removal or a setup while the chooser shows', () => {
    const s = run({ type: 'probe', webcamHere: true, suggest: 'set-up' })
    expect(reduceMode(s, { type: 'suggest', suggest: '' }).suggest).toBe('')
    expect(reduceMode(s, { type: 'suggest', suggest: 'set-up' })).toBe(s)
  })

  it('shows that the server has ended after two missed pings in a row, and not while the app is closed to move it', () => {
    const chooser = reduceMode(initialMode, { type: 'probe', webcamHere: true, suggest: '' })
    const miss = { type: 'ping', ok: false } as const
    expect([miss, { type: 'ping', ok: true } as const, miss].reduce(reduceMode, chooser).mode).toBe('chooser')
    expect(reduceMode(reduceMode(chooser, miss), miss).mode).toBe('gone')
    const closed = reduceMode(chooser, { type: 'lock', why: 'closed' })
    expect(reduceMode(reduceMode(closed, miss), miss)).toBe(closed)
  })
})
