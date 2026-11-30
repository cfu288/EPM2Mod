import { filmById, slots } from './films'
import { crc32, decodeBase64, nameProblem, packLooks, RECORD_BYTES } from './lookfile'
import { lookFile, type SlotItem } from './selection'

/** Twelve rows: the films of `data/films/card-looks.json`, the look list whose file docs/reference/look-file-format.md gives. */
const TWELVE = [
  'portra-400',
  'gold-200',
  'superia-400',
  'superia-reala',
  'natura-1600',
  'kodachrome',
  'ektachrome',
  'velvia-50',
  'vision3-500t',
  'fp-100c',
  'tri-x',
  'double-x',
]
const twelve = (): SlotItem[] => TWELVE.map((filmId) => ({ key: filmId, filmId }))

async function sha256(bytes: Uint8Array): Promise<string> {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes as BufferSource))
  return Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('')
}

describe('the look file', () => {
  it('packs twelve films to the bytes of `epm2mod films pack data/films/card-looks.json` (docs/reference/look-file-format.md)', async () => {
    expect(await sha256(lookFile(twelve()))).toBe('d566f667f563bf7f5f201f9603d50b7f3536d0886482b2561b311955c0e82598')
  })

  it('packs a mix of films as `epm2mod films set` does with the same choices', async () => {
    const mix: Record<number, string> = { 1: 'velvia', 5: 'double-x', 11: 'vision3-250d' }
    const items = twelve().map((item, i) => ({ ...item, filmId: mix[i] ?? item.filmId }))
    expect(await sha256(lookFile(items))).toBe('dd61569e89fedb75659793ee2dee0f469cc15693a0ce5bd8d2ba1578f6097734')
  })

  it('writes the header fields and a CRC-32 of bytes 16 to the end', () => {
    const film = filmById('c200')
    const file = packLooks([{ record: decodeBase64(film.record), art: 3, name: film.name }])
    const view = new DataView(file.buffer)
    expect(file.length).toBe(32 + RECORD_BYTES)
    expect(String.fromCharCode(...file.subarray(0, 4))).toBe('EPLK')
    expect(view.getUint32(12, true)).toBe(crc32(file.subarray(16)))
    expect(file[32]).toBe(2)
    expect(String.fromCharCode(...file.subarray(36, 40))).toBe('C200')
    expect(file[40]).toBe(0)
  })

  it('refuses names the camera cannot show and two looks for one slot', () => {
    expect(nameProblem('')).not.toBeNull()
    expect(nameProblem('x'.repeat(17))).not.toBeNull()
    expect(nameProblem('Portra é')).not.toBeNull()
    const record = decodeBase64(filmById('c200').record)
    expect(() =>
      packLooks([
        { record, art: 1, name: 'a' },
        { record, art: 1, name: 'b' },
      ]),
    ).toThrow()
  })

  it('packs only the filled slots', () => {
    const items = twelve().map((item, i) => (i === 0 ? { ...item, filmId: null } : item))
    const file = lookFile(items)
    expect(file[5]).toBe(11)
    expect(file[32]).toBe(1)
  })

  it('every slot names its Olympus art filter', () => {
    expect(slots.map((slot) => slot.entry)).toEqual([
      'Pop Art',
      'Soft Focus',
      'Pale&Light Color',
      'Light Tone',
      'Grainy Film',
      'Pin Hole',
      'Diorama',
      'Cross Process',
      'Gentle Sepia',
      'Dramatic Tone',
      'Key Line',
      'Watercolor',
    ])
  })
})
