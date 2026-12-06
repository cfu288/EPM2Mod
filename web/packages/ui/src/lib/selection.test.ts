import { addFilm, choicesOf, moveSlot, olympusSlots, removeFilm, type SlotItem } from './selection'

const FOUR = ['portra-400', 'ektachrome', 'pro-400h', 'kodachrome']
const rows = (): SlotItem[] => FOUR.map((filmId) => ({ key: filmId, filmId }))

describe('the slots', () => {
  it('move a film to another place; the ones between shift by one', () => {
    const slots = moveSlot(rows(), 0, 2)
    expect(slots.map((s) => s.filmId).slice(0, 4)).toEqual(['ektachrome', 'pro-400h', 'portra-400', 'kodachrome'])
  })

  it('empty a slot and put another film in, each film once', () => {
    let slots = removeFilm(rows(), 3)
    expect(slots[3]?.filmId).toBeNull()
    slots = addFilm(slots, 3, 'c200')
    expect(slots[3]?.filmId).toBe('c200')
    expect(addFilm(slots, 3, 'portra-400')).toEqual(slots)
  })

  it('name every slot in the choices: a film, or olympus for a slot without one', () => {
    expect(choicesOf(removeFilm(rows(), 1)).slice(0, 3)).toEqual(['ART1=portra-400', 'ART2=olympus', 'ART3=pro-400h'])
    expect(choicesOf(olympusSlots())).toHaveLength(12)
    expect(new Set(choicesOf(olympusSlots()).map((choice) => choice.split('=')[1]))).toEqual(new Set(['olympus']))
  })
})
