// The camera's stock tables, read in the browser from a firmware file the reader has, and kept in IndexedDB.
// The tables are Olympus's data: the page holds only their checksum, and the file is read locally, never sent.
import { request } from '../customLooks'
import type { FirmwareTables } from './model'
import { REGION_WORDS } from './regions'

/** SHA-256 of the three tables as the firmware holds them, one after the other. */
export const TABLES_SHA256 = '9314596af199b15cb9ad99222af8c2a24236fe88897fe551e3f208a392b2f1e1'
/** Where each table starts in the payload of the file's first block, and its bytes (the addresses of cli/src/epm2mod/lutfit.py). */
const PLACES = [
  [0x7e74e9bc - 0x7e421020, 512], // the base gamma
  [0x7e75b8f0 - 0x7e421020, 512], // the identity table
  [0x7e76c3c8 - 0x7e421020, 2 * REGION_WORDS], // Natural's 12-region table
] as const
// The container (cli/src/epm2mod/container.py): a 32-byte header, then the payload in scrambled 16-byte rows.
const HEADER = 32
const ROW = 16
/** Position, in a scrambled row, of each byte of the plain row; every byte is also inverted. */
const LANES = [1, 3, 0, 2, 6, 4, 7, 5, 11, 10, 9, 8, 13, 14, 12, 15]

/** The plain bytes of one table: only its rows are read from the file. */
async function plain(file: Blob, offset: number, bytes: number): Promise<Uint8Array<ArrayBuffer>> {
  const first = offset - (offset % ROW)
  const rows = new Uint8Array(await file.slice(HEADER + first, HEADER + first + bytes + ROW).arrayBuffer())
  const out = new Uint8Array(rows.length)
  for (let i = 0; i < rows.length; i++) out[i] = (rows[i - (i % ROW) + (LANES[i % ROW] ?? 0)] ?? 0) ^ 0xff
  return out.subarray(offset - first, offset - first + bytes)
}

/**
 * The tables of a firmware file for the E-PM2 (Olympus's 1.6 or an EPM2Mod build), or null when the file does not
 * hold them: any other file, another camera, another version. `sha256` is the checksum the tables must have.
 */
export async function tablesOfFirmware(file: Blob, sha256 = TABLES_SHA256): Promise<FirmwareTables | null> {
  const parts = await Promise.all(PLACES.map(([offset, bytes]) => plain(file, offset, bytes)))
  const bytes = new Uint8Array(await new Blob(parts).arrayBuffer())
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  if (Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('') !== sha256) return null
  const view = new DataView(bytes.buffer)
  const table = (at: number, words: number) => Array.from({ length: words }, (_, i) => view.getUint16(at + 2 * i, true))
  return { base: table(0, 256), identity: table(512, 256), regions: table(1024, REGION_WORDS) }
}

// Its own database, so that the custom looks' database keeps its version.
const DB = 'epm2mod-camera'
const STORE = 'tables'
const KEY = 'stock'

async function store(mode: IDBTransactionMode) {
  const r = indexedDB.open(DB, 1)
  r.onupgradeneeded = () => {
    r.result.createObjectStore(STORE)
  }
  return (await request(r)).transaction(STORE, mode).objectStore(STORE)
}

/** The tables an earlier visit kept, or null (none yet, or a browser without IndexedDB). */
export async function storedTables(): Promise<FirmwareTables | null> {
  try {
    const kept = await request((await store('readonly')).get(KEY) as IDBRequest<Partial<FirmwareTables> | undefined>)
    // an earlier version of the page kept no regions: then the reader's file is read again
    return kept?.base && kept.identity && kept.regions
      ? { base: kept.base, identity: kept.identity, regions: kept.regions }
      : null
  } catch {
    return null
  }
}

/** Keep the tables for later visits. False when the browser cannot (a private window): they then last for this visit. */
export async function storeTables(tables: FirmwareTables): Promise<boolean> {
  try {
    await request((await store('readwrite')).put(tables, KEY))
    return true
  } catch {
    return false
  }
}
