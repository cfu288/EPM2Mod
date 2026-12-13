import { canShoot, canStart, initial, reduce, running } from './tetherFlow'
import type { TetherState } from './api'

const run = (status: TetherState['status'], more: Partial<TetherState> = {}): TetherState => ({
  status,
  folder: '/path/to/Capture',
  only: 'both',
  ...more,
})

describe('the tether page flow', () => {
  it('starts with no folder, and keeps one the user typed', () => {
    const loaded = reduce(initial, {
      type: 'loaded',
      run: run('idle', { folder: '' }),
    })
    expect(loaded.folder).toBe('')
    const typed = reduce({ ...initial, folder: '/x' }, { type: 'loaded', run: run('idle') })
    expect(typed.folder).toBe('/x')
  })

  it('knows when the system does not offer tethering', () => {
    expect(reduce(initial, { type: 'loaded', run: run('idle', { available: false }) }).unavailable).toBe(true)
    expect(reduce(initial, { type: 'loaded', run: run('idle', { available: true }) }).unavailable).toBe(false)
  })

  it('comes back to a run that is still going after a reload', () => {
    const state = reduce(initial, { type: 'loaded', run: run('connected', { only: 'raw' }) })
    expect([state.phase, state.keep, state.folder]).toEqual(['running', 'raw', '/path/to/Capture'])
  })

  it('needs a full path to start', () => {
    expect(canStart({ ...initial, folder: 'Capture' })).toBe(false)
    expect(canStart({ ...initial, folder: '/path/to/Capture' })).toBe(true)
    expect(canStart({ ...initial, folder: '~/Pictures' })).toBe(true)
  })

  it('takes photos only while the camera is connected', () => {
    let state = reduce({ ...initial, folder: '/f' }, { type: 'started', run: run('waiting') })
    expect(canShoot(state)).toBe(false)
    state = reduce(state, { type: 'polled', run: run('connected') })
    expect(canShoot(state)).toBe(true)
    state = reduce(state, { type: 'polled', run: run('reconnecting') })
    expect(canShoot(state)).toBe(false)
    expect(running(state.run)).toBe(true)
  })

  it('goes back to setup for the next set with the same files to keep and no folder, and a late poll does not reopen the run', () => {
    let state = reduce({ ...initial, folder: '/f', keep: 'jpeg' }, { type: 'started', run: run('connected') })
    state = reduce(state, { type: 'polled', run: run('stopped', { photos: 3 }) })
    state = reduce(state, { type: 'again' })
    expect([state.phase, state.folder, state.keep, state.run, state.newSession]).toEqual([
      'setup',
      '',
      'jpeg',
      null,
      true,
    ])
    expect(reduce(state, { type: 'polled', run: run('connected') })).toBe(state)
  })

  it('goes back to setup with the same folder to change the settings', () => {
    let state = reduce({ ...initial, folder: '/f', keep: 'raw' }, { type: 'started', run: run('stopped') })
    state = reduce(state, { type: 'settings' })
    expect([state.phase, state.folder, state.keep]).toEqual(['setup', '/f', 'raw'])
  })

  it('keeps the last folder to choose it again after Use another folder', () => {
    let state = reduce({ ...initial, folder: '/f' }, { type: 'started', run: run('stopped') })
    state = reduce(state, { type: 'again' })
    expect([state.folder, state.lastFolder]).toEqual(['', '/f'])
    expect(reduce(state, { type: 'folder', folder: state.lastFolder }).folder).toBe('/f')
  })

  it('clears a problem when the folder changes', () => {
    const state = reduce({ ...initial, problem: 'the folder needs its full path' }, { type: 'folder', folder: '/f' })
    expect(state.problem).toBeNull()
  })
})
