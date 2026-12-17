import type { FitDone } from '../lib/lut'
import { parseCube } from '../lib/lut/cube'
import { canStart, initial, reduce, type Action, type LutFile, type State } from './lutFlow'

const run = (...actions: Action[]) => actions.reduce(reduce, initial('a.jpg'))
const lut = (name: string): LutFile => ({ name, cube: parseCube('LUT_1D_SIZE 2\n0 0 0\n1 1 1\n') })
const chosen = (file: LutFile): Action => ({ type: 'lut', file, error: null, note: null, name: file.name })
/** A fit's result whose record is the one byte `mark`. */
const fitOf = (mark: number) => ({ type: 'done', record: Uint8Array.from([mark]) }) as FitDone
const FIRST = lut('First')
const SECOND = lut('Second')
const fittingFirst: State = run(chosen(FIRST), { type: 'start' }, { type: 'progress', file: FIRST, step: 300 })

describe('the LUT flow', () => {
  it('starts a fit only for a chosen LUT that has no fit running and no result', () => {
    expect(canStart(run())).toBe(false)
    expect(run({ type: 'start' }).step).toBeNull()
    expect(canStart(run(chosen(FIRST)))).toBe(true)
    expect(canStart(fittingFirst)).toBe(false)
    expect(reduce(fittingFirst, { type: 'start' })).toBe(fittingFirst)
    expect(canStart(reduce(fittingFirst, { type: 'fitted', file: FIRST, fit: fitOf(1) }))).toBe(false)
  })

  it('follows a fit from its progress to its result, or to the reason it failed', () => {
    expect(fittingFirst).toMatchObject({ step: 300, fit: null, error: null })
    expect(reduce(fittingFirst, { type: 'fitted', file: FIRST, fit: fitOf(1) })).toMatchObject({
      file: FIRST,
      step: null,
      fit: fitOf(1),
    })
    const failed = reduce(fittingFirst, { type: 'failed', file: FIRST, error: 'no fit' })
    expect(failed).toMatchObject({ step: null, fit: null, error: 'no fit' })
    expect(canStart(failed)).toBe(true)
  })

  it('gives another LUT a clean start, whatever the fit of the one before it still reports', () => {
    const replaced = reduce(fittingFirst, chosen(SECOND))
    expect(replaced).toMatchObject({ file: SECOND, name: 'Second', step: null, fit: null })
    for (const late of [
      { type: 'progress', file: FIRST, step: 600 },
      { type: 'fitted', file: FIRST, fit: fitOf(1) },
      { type: 'failed', file: FIRST, error: 'no fit' },
    ] as const) {
      expect(reduce(replaced, late)).toBe(replaced)
      // also while the new LUT's own fit runs
      const fittingSecond = reduce(replaced, { type: 'start' })
      expect(reduce(fittingSecond, late)).toBe(fittingSecond)
    }
    // and a result that came before the fit of this LUT started is not taken either
    expect(reduce(replaced, { type: 'fitted', file: SECOND, fit: fitOf(2) })).toBe(replaced)
  })

  it('drops the result when a LUT is refused, and keeps the name when it cannot be read', () => {
    const fitted = reduce(fittingFirst, { type: 'fitted', file: FIRST, fit: fitOf(1) })
    const refused = reduce(fitted, {
      type: 'lut',
      file: null,
      error: 'not for finished pictures',
      note: null,
      name: 'Log',
    })
    expect(refused).toMatchObject({ file: null, fit: null, error: 'not for finished pictures', name: 'Log' })
    expect(canStart(refused)).toBe(false)
    expect(reduce(fitted, { type: 'lut', file: null, error: 'a web page', note: null }).name).toBe('First')
  })

  it('fits a refused LUT only when the reader says it is made for finished pictures', () => {
    const file = lut('velvia_sRGB.cube')
    const refused = reduce(initial(''), { type: 'lut', file: null, error: 'refused', note: null, refused: file })
    expect(canStart(refused)).toBe(false)
    const taken = reduce(refused, { type: 'override' })
    expect([taken.file, taken.refused, taken.error, canStart(taken)]).toEqual([file, null, null, true])
    // another LUT forgets the refused one
    const next = reduce(refused, chosen(lut('Plain.cube')))
    expect(reduce(next, { type: 'override' }).file?.name).toBe('Plain.cube')
  })

  it('is ready for the next LUT after a save, unless another LUT was chosen meanwhile', () => {
    const fitted = reduce(fittingFirst, { type: 'fitted', file: FIRST, fit: fitOf(1) })
    expect(reduce(fitted, { type: 'saved', file: FIRST })).toMatchObject({
      file: null,
      fit: null,
      note: null,
      name: '',
    })
    const other = reduce(fitted, chosen(SECOND))
    expect(reduce(other, { type: 'saved', file: FIRST })).toBe(other)
  })

  it('keeps the photo, the name and what the firmware file gave', () => {
    const state = run(
      { type: 'photo', photo: 'b.jpg' },
      { type: 'name', name: 'Mine' },
      { type: 'firmware', read: null, error: 'not the firmware file' },
    )
    expect(state).toMatchObject({
      photo: 'b.jpg',
      name: 'Mine',
      firmwareRead: null,
      firmwareError: 'not the firmware file',
    })
    expect(reduce(state, { type: 'firmware', read: 'kept', error: null })).toMatchObject({
      firmwareRead: 'kept',
      firmwareError: null,
    })
  })
})
