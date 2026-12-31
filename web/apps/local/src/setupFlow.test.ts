import { describe, expect, it } from 'vitest'
import {
  autoCheck,
  deviceProblem,
  initialSetup,
  installed,
  line,
  problemParts,
  reduceSetup,
  resumed,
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
    expect(screen(reduceSetup(s, checked('ok')))).toBe('menubar')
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

  it("step 3 is the camera's switch, and an allowed camera skips it (A3)", () => {
    let s = run(device('off', 'on'), checked('ok'))
    expect([screen(s), step(screen(s))]).toEqual(['allow', 3])
    s = reduceSetup(s, { type: 'deviceTurn' })
    expect(screen(s)).toBe('approve')
    // the server has not seen the press yet: it stays pressed
    expect(screen(reduceSetup(s, device('off', 'on')))).toBe('approve')
    expect(screen(reduceSetup(s, device('waiting', 'on')))).toBe('approve')
    expect(screen(run(device('move'), checked('ok')))).toBe('move')
    expect(screen(run(device('error', 'on', 'failed: x (OSSystemExtensionError 8)'), checked('ok')))).toBe('new-copy')
    expect(screen(run(device('error', 'on', 'failed: x (OSSystemExtensionError 13)'), checked('ok')))).toBe(
      'ext-problem',
    )
    const allowed = run(device('on'), checked('ok'))
    expect([screen(allowed), step(screen(allowed))]).toEqual(['menubar', 2])
  })

  it('step 2 turns on the menu bar app, before macOS allows the camera (A4)', () => {
    expect(step(screen(run(device('off'), checked('ok'))))).toBe(2)
    expect(screen(run(device('off'), checked('ok'), { type: 'menubarTurn' }, device('off', 'on')))).toBe('allow')
    let s = run(device('on'), checked('ok'), { type: 'menubarTurn' })
    expect(s.menubar).toBe('turning-on')
    // a poll from before the press does not undo it
    expect(reduceSetup(s, device('on', 'off')).menubar).toBe('turning-on')
    s = reduceSetup(s, device('on', 'on'))
    expect(screen(s)).toBe('done')
    expect(line(s)).toBe('Use the webcam and tethering from the camera icon in the menu bar.')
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

describe('each step follows the live state (owner, 2026-12-17)', () => {
  const camera = (on: boolean, status: SetupState['check']['status'] = 'ok') =>
    ({ type: 'server', check: { status, error: '', problem: '' }, camera: on }) as const

  it('the camera leaves mid-setup: step 1 comes back; it comes back: the page checks it again and moves on', () => {
    let s = run(device('off'), camera(true))
    expect(screen(s)).toBe('menubar')
    // the server clears its check when the camera leaves the bus
    s = reduceSetup(s, camera(false, ''))
    expect([screen(s), step(screen(s)), autoCheck(s)]).toEqual(['connect', 1, false])
    s = reduceSetup(s, camera(true, ''))
    expect(autoCheck(s)).toBe(true)
    s = reduceSetup(s, { type: 'check', auto: true })
    expect([screen(s), autoCheck(s)]).toEqual(['checking', false])
    expect(screen(reduceSetup(s, camera(true)))).toBe('menubar')
  })

  it('a failed check is not repeated by itself while the camera stays', () => {
    const s = run(device('off'), { ...checked('error', 'firmware', 'x'), camera: true })
    expect([screen(s), autoCheck(s)]).toEqual(['firmware', false])
  })

  it("macOS runs an earlier build's camera: step 3 asks to update it, and the update moves on", () => {
    let s = run(device('update', 'on'), camera(true))
    expect([screen(s), step(screen(s))]).toEqual(['update', 3])
    expect(line(s)).toBe('This Mac still uses the camera from an earlier copy of EPM2Mod. Update it to this copy.')
    s = reduceSetup(s, { type: 'deviceTurn' })
    expect(screen(s)).toBe('updating')
    expect(screen(reduceSetup(s, device('update', 'on')))).toBe('updating')
    expect(screen(reduceSetup(s, device('on', 'on')))).toBe('done')
  })

  it('a refusal while an earlier build runs says so, not "did not find the webcam"', () => {
    const s = run({ ...device('error', 'on', 'failed: x (OSSystemExtensionError 4)'), update: true }, camera(true))
    expect(line(s)).toBe(
      'This Mac still uses the camera from an earlier copy of EPM2Mod. Select Try again to update it.',
    )
    expect(deviceProblem('failed: x (OSSystemExtensionError 4)')).toMatch(/did not find the webcam/)
  })

  it('the menu bar app is not running: step 2 offers to start it', () => {
    let s = run(device('on', 'stopped'), camera(true))
    expect([screen(s), step(screen(s))]).toEqual(['menubar-stopped', 2])
    s = reduceSetup(s, { type: 'menubarTurn' })
    expect(reduceSetup(s, device('on', 'stopped')).menubar).toBe('turning-on')
    expect(screen(reduceSetup(s, device('on', 'on')))).toBe('done')
  })

  it('a setup that opens on a later step says which steps are done, until the user presses a step', () => {
    expect(resumed(run(device('off', 'on'), camera(true)))).toBe('Steps 1 and 2 are already complete on this Mac.')
    expect(resumed(run(device('off'), camera(true)))).toBe(
      'Step 1 is complete: the camera is connected and has the webcam firmware.',
    )
    expect(resumed(run(device('off'), camera(false, '')))).toBe('')
    expect(resumed(run(device('off'), camera(true), { type: 'deviceTurn' }, device('on', 'off')))).toBe('')
  })

  it('the first screen shows the webcam set up while something is left to do', () => {
    expect(installed({ status: 'on', menubar: 'on' })).toBe(true)
    expect(installed({ status: 'update', menubar: 'stopped' })).toBe(true)
    expect(installed({ status: 'off', menubar: 'stopped' })).toBe(false)
    expect(installed({ status: 'on', menubar: 'off' })).toBe(false)
  })
})
