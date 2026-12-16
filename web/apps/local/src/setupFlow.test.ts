import { describe, expect, it } from 'vitest'
import {
  deviceProblem,
  initialSetup,
  line,
  problemParts,
  reduceSetup,
  screen,
  setUp,
  step,
  type SetupAction,
  type SetupState,
} from './setupFlow'

const run = (...actions: SetupAction[]) => actions.reduce(reduceSetup, initialSetup)
const device = (status: SetupState['device']['status'], menubar: SetupState['menubar'] = 'off', error = '') =>
  ({ type: 'device', status, error, macos: 15, menubar }) as const
const checked = (status: SetupState['check']['status'], problem = '', error = '') =>
  ({ type: 'server', check: { status, error, problem }, firmware: { need: '2027.02.15', installer: true } }) as const

describe('the webcam setup (A2 to A4)', () => {
  it('starts at step 1 and waits for Check the camera', () => {
    const s = run(device('off'), checked(''))
    expect([screen(s), step(screen(s)), line(s)]).toEqual(['connect', 1, 'Connect your camera to this Mac.'])
  })

  it('keeps a pressed check until the server runs it', () => {
    const s = run(device('off'), { type: 'check' }, checked(''))
    expect(screen(s)).toBe('checking')
    expect(screen(reduceSetup(s, checked('ok')))).toBe('allow')
  })

  it('a camera with other firmware goes to the firmware screen (A2)', () => {
    const s = run(
      device('off'),
      checked('error', 'firmware', "this camera runs Olympus's firmware, which has no webcam"),
    )
    expect(screen(s)).toBe('firmware')
    expect(line(s)).toBe('This camera needs the webcam firmware: EPM2Mod 2027.02.15 or later.')
  })

  it('no camera shows the cause and what to do (A2)', () => {
    const error = 'no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP (ImageCaptureCore sees x)'
    const s = run(device('off'), checked('error', 'no-camera', error))
    expect(screen(s)).toBe('check-problem')
    expect(line(s)).toBe('No Olympus camera in USB mode MTP.')
    expect(problemParts(error)[1]).toBe('Connect it, switch it on and choose MTP.')
  })

  it("step 2 is the camera's switch, and an allowed camera skips it (A3)", () => {
    let s = run(device('off'), checked('ok'))
    expect([screen(s), step(screen(s))]).toEqual(['allow', 2])
    s = reduceSetup(s, { type: 'deviceTurn' })
    expect(screen(s)).toBe('approve')
    // the server has not seen the press yet: it stays pressed
    expect(screen(reduceSetup(s, device('off')))).toBe('approve')
    expect(screen(reduceSetup(s, device('waiting')))).toBe('approve')
    expect(screen(run(device('move'), checked('ok')))).toBe('move')
    expect(screen(run(device('error', 'off', 'failed: x (OSSystemExtensionError 8)'), checked('ok')))).toBe('new-copy')
    expect(screen(run(device('error', 'off', 'failed: x (OSSystemExtensionError 13)'), checked('ok')))).toBe(
      'ext-problem',
    )
    const allowed = run(device('on'), checked('ok'))
    expect([screen(allowed), step(screen(allowed))]).toEqual(['menubar', 3])
  })

  it('step 3 turns on the menu bar app, then the done screen (A4)', () => {
    let s = run(device('on'), checked('ok'), { type: 'menubarTurn' })
    expect(s.menubar).toBe('turning-on')
    // a poll from before the press does not undo it
    expect(reduceSetup(s, device('on', 'off')).menubar).toBe('turning-on')
    s = reduceSetup(s, device('on', 'on'))
    expect(screen(s)).toBe('done')
    expect(line(s)).toBe('The webcam is in your menu bar. Choose EPM2Mod E-PM2 in any video app.')
    expect(setUp(s)).toBe(true)
    expect(screen(reduceSetup(s, { type: 'menubarFailed', error: 'x' }))).toBe('menubar-problem')
    expect(screen(run(device('on', 'approval'), checked('ok')))).toBe('menubar-approval')
  })

  it('a set-up webcam is done without a check', () => {
    expect(screen(run(device('on', 'on')))).toBe('done')
  })

  it('is unavailable outside the Mac app, and closed after Close EPM2Mod', () => {
    expect(screen(run(device('unavailable')))).toBe('unavailable')
    expect(screen(run(device('move'), checked('ok'), { type: 'closed', kind: 'move' }))).toBe('closed')
  })

  it("says macOS's refusals in plain words", () => {
    expect(deviceProblem('failed: x (OSSystemExtensionError 10)')).toMatch(/administrator/)
    expect(deviceProblem('failed: the request timed out')).toBe('The request timed out. Select Try again.')
  })
})
