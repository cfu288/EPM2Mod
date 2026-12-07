import { act, render, renderHook, screen, waitFor } from '@testing-library/react'
import { FilmLibrary } from '../components/FilmLibrary'
import { filmOfLook, memoryRepository, openCustomLooks, type CustomLook } from './customLooks'
import { filmById, films } from './films'
import { unusedFilms } from './selection'
import { useCustomLooks } from './useCustomLooks'
import { useLooks } from './useLooks'

const look = (id: string, date: string, name = id): CustomLook => ({
  id,
  name,
  record: Uint8Array.from([1, 2, 3]),
  summary: { grade: 'close', groups: [] },
  source: `${id}.cube`,
  date,
})

describe('the custom look repositories', () => {
  it('keep looks in memory, list them oldest first, and remove them', async () => {
    const repo = memoryRepository()
    await repo.save(look('b', '2026-12-02T00:00:00Z'))
    await repo.save(look('a', '2026-12-01T00:00:00Z'))
    expect((await repo.list()).map((l) => l.id)).toEqual(['a', 'b'])
    await repo.save(look('a', '2026-12-01T00:00:00Z', 'Renamed'))
    expect((await repo.get('a'))?.name).toBe('Renamed')
    await repo.remove('a')
    expect((await repo.list()).map((l) => l.id)).toEqual(['b'])
    expect(await repo.get('a')).toBeUndefined()
  })

  it('tell their listeners after a save or a remove, until they unsubscribe', async () => {
    const repo = memoryRepository()
    const listener = vi.fn()
    const stop = repo.subscribe(listener)
    await repo.save(look('a', '2026-12-01T00:00:00Z'))
    await repo.remove('a')
    expect(listener).toHaveBeenCalledTimes(2)
    stop()
    await repo.save(look('b', '2026-12-01T00:00:00Z'))
    expect(listener).toHaveBeenCalledTimes(2)
  })

  it('are one per page, and still work without IndexedDB (jsdom has none)', async () => {
    const repo = openCustomLooks()
    expect(openCustomLooks()).toBe(repo)
    const listener = vi.fn()
    repo.subscribe(listener)
    await repo.save(look('x', '2026-12-01T00:00:00Z'))
    expect((await repo.list()).map((l) => l.id)).toEqual(['x'])
    expect(listener).toHaveBeenCalled()
    await repo.remove('x')
  })
})

describe('custom looks in the look pack builder', () => {
  const custom = filmOfLook(look('x', '2026-12-01T00:00:00Z', 'My LUT'))

  it('become films with the record in base64, the source file and the custom flag', () => {
    expect(custom).toMatchObject({ id: 'custom-x', name: 'My LUT', kind: 'x.cube', record: 'AQID', custom: true })
  })

  it('come after every built-in film simulation', () => {
    const unused = unusedFilms([], [...films, custom])
    expect(unused.at(-1)).toBe(custom)
    expect(unused.slice(0, films.length)).toEqual(films)
  })

  it('are labelled Custom', () => {
    render(<FilmLibrary films={[filmById('portra-400'), custom]} target="ART 1" onAdd={vi.fn()} />)
    expect(screen.getAllByText('Custom')).toHaveLength(1)
  })

  it('are read again when the storage changes, and a deleted one leaves its row empty', async () => {
    const repo = memoryRepository()
    const { result } = renderHook(() => {
      const custom = useCustomLooks(repo)
      return { custom, looks: useLooks(() => [{ key: 'custom-a', filmId: 'custom-a' }], custom) }
    })
    expect(result.current.looks.items[0]?.filmId).toBeNull()
    await act(() => repo.save(look('a', '2026-12-01T00:00:00Z', 'Mine')))
    await waitFor(() => {
      expect(result.current.custom.map((f) => f.name)).toEqual(['Mine'])
    })
    expect(result.current.looks.items[0]?.filmId).toBe('custom-a')
    await act(() => repo.remove('a'))
    await waitFor(() => {
      expect(result.current.looks.items[0]?.filmId).toBeNull()
    })
  })
})
