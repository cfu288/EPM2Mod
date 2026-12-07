// Film simulations made from the reader's own LUTs, kept in the browser (IndexedDB, or memory when it is unavailable).
import type { Film } from './films'
import type { Grade, GroupScore } from './lut/groups'

/** A fitted LUT as stored: its look record and what the fit scored. */
export interface CustomLook {
  id: string
  /** The name on the camera, 1 to 16 printable ASCII characters. */
  name: string
  /** The 1,708-byte look record. */
  record: Uint8Array
  summary: { grade: Grade; groups: GroupScore[] }
  /** The .cube file it was made from, and when (ISO 8601). */
  source: string
  date: string
}

export interface CustomLookRepository {
  /** Every stored look, oldest first. */
  list: () => Promise<CustomLook[]>
  get: (id: string) => Promise<CustomLook | undefined>
  save: (look: CustomLook) => Promise<void>
  remove: (id: string) => Promise<void>
  /** Call `listener` after every save or remove, in this page and (openCustomLooks) in the browser's other tabs. */
  subscribe: (listener: () => void) => () => void
}

/** A list of listeners that a repository calls after a change. */
function listeners() {
  const all = new Set<() => void>()
  return {
    notify: () => {
      all.forEach((listener) => {
        listener()
      })
    },
    subscribe: (listener: () => void) => {
      all.add(listener)
      return () => {
        all.delete(listener)
      }
    },
  }
}

const byDate = (a: CustomLook, b: CustomLook) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id)

/** A repository that lasts until the page closes (tests, and browsers without IndexedDB). */
export function memoryRepository(initial: readonly CustomLook[] = []): CustomLookRepository {
  const looks = new Map(initial.map((look) => [look.id, look]))
  const changes = listeners()
  return {
    list: () => Promise.resolve([...looks.values()].sort(byDate)),
    get: (id) => Promise.resolve(looks.get(id)),
    save: (look) => {
      looks.set(look.id, look)
      changes.notify()
      return Promise.resolve()
    },
    remove: (id) => {
      looks.delete(id)
      changes.notify()
      return Promise.resolve()
    },
    subscribe: changes.subscribe,
  }
}

const DB = 'epm2mod'
const STORE = 'custom-looks'

export function request<T>(r: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    r.onsuccess = () => {
      resolve(r.result)
    }
    r.onerror = () => {
      reject(r.error ?? new Error('IndexedDB request failed'))
    }
  })
}

/**
 * The looks in the browser's IndexedDB (database "epm2mod", store "custom-looks"). IndexedDB has no change events:
 * this repository tells only its own listeners; openCustomLooks also tells the other tabs.
 */
export function indexedDbRepository(factory: IDBFactory = indexedDB): CustomLookRepository {
  const changes = listeners()
  let db: Promise<IDBDatabase> | null = null
  const open = () => {
    if (!db) {
      const r = factory.open(DB, 1)
      r.onupgradeneeded = () => {
        r.result.createObjectStore(STORE, { keyPath: 'id' })
      }
      db = request(r)
    }
    return db
  }
  const store = async (mode: IDBTransactionMode) => (await open()).transaction(STORE, mode).objectStore(STORE)
  return {
    list: async () => (await request((await store('readonly')).getAll() as IDBRequest<CustomLook[]>)).sort(byDate),
    get: async (id) =>
      (await request((await store('readonly')).get(id) as IDBRequest<CustomLook | undefined>)) ?? undefined,
    save: async (look) => {
      await request((await store('readwrite')).put(look))
      changes.notify()
    },
    remove: async (id) => {
      await request((await store('readwrite')).delete(id))
      changes.notify()
    },
    subscribe: changes.subscribe,
  }
}

/** The channel on which a page tells the browser's other tabs that the custom looks changed. */
export const CHANNEL = 'epm2mod-custom-looks'

/**
 * The repository the page uses, one per page: IndexedDB, switching for the rest of the visit to memory (holding what
 * was already listed or saved) when IndexedDB is missing or fails, so the page keeps working in private windows.
 * After a save or remove it tells its listeners and, on a BroadcastChannel, the other tabs, whose repositories then
 * tell theirs. A tab that fell back to memory keeps its own looks: the others' changes only make it list again.
 */
export function openCustomLooks(): CustomLookRepository {
  shared ??= sharedRepository()
  return shared
}

let shared: CustomLookRepository | null = null

function sharedRepository(): CustomLookRepository {
  const memory = memoryRepository()
  let primary: CustomLookRepository | null = typeof indexedDB === 'undefined' ? null : indexedDbRepository()
  const changes = listeners()
  const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel(CHANNEL)
  if (channel)
    channel.onmessage = () => {
      changes.notify()
    }
  const changed = () => {
    changes.notify()
    channel?.postMessage('changed')
  }
  const run = async <T>(act: (repo: CustomLookRepository) => Promise<T>): Promise<T> => {
    if (primary) {
      try {
        return await act(primary)
      } catch {
        primary = null
      }
    }
    return act(memory)
  }
  return {
    list: () =>
      run(async (repo) => {
        const looks = await repo.list()
        if (repo !== memory) await Promise.all(looks.map((look) => memory.save(look)))
        return looks
      }),
    get: (id) => run((repo) => repo.get(id)),
    save: async (look) => {
      await memory.save(look)
      await run((repo) => repo.save(look))
      changed()
    },
    remove: async (id) => {
      await memory.remove(id)
      await run((repo) => repo.remove(id))
      changed()
    },
    subscribe: changes.subscribe,
  }
}

/** A stored look as a film simulation of the ART-menu editor. */
export function filmOfLook(look: CustomLook): Film {
  return {
    id: `custom-${look.id}`,
    name: look.name,
    film: look.name,
    kind: look.source,
    medium: '',
    note: '',
    license: '',
    record: btoa(String.fromCharCode(...look.record)),
    custom: true,
  }
}
