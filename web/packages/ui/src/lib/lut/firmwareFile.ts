// The camera's two stock tone tables, read in the browser from a firmware file the reader has, and kept in IndexedDB.
// The tables are Olympus's data: the page holds only their checksum, and the file is read locally, never sent.
import { request } from '../customLooks'
import type { FirmwareTables } from './model'

/** SHA-256 of the two tables as the firmware holds them: the base gamma, then the identity table, 512 bytes each. */
export const TABLES_SHA256 = 'e17b67689070bcb1ce9e0a181b75a30c414a15ce6ec0f0f3cda1ebac9deb32dc'
const TABLE_BYTES = 512
/** Where each table starts in the payload of the file's first block (the addresses of web/scripts/export_lut_model.py). */
const OFFSETS = [0x7e74e9bc - 0x7e421020, 0x7e75b8f0 - 0x7e421020] as const
// The container (cli/src/epm2mod/container.py): a 32-byte header, then the payload in scrambled 16-byte rows.
const HEADER = 32
const ROW = 16
/** Position, in a scrambled row, of each byte of the plain row; every byte is also inverted. */
const LANES = [1, 3, 0, 2, 6, 4, 7, 5, 11, 10, 9, 8, 13, 14, 12, 15]

/** The plain bytes of one table: only its rows are read from the file. */
async function plain(file: Blob, offset: number): Promise<Uint8Array> {
  const first = offset - (offset % ROW)
  const rows = new Uint8Array(await file.slice(HEADER + first, HEADER + first + TABLE_BYTES + ROW).arrayBuffer())
  const out = new Uint8Array(rows.length)
  for (let i = 0; i < rows.length; i++) out[i] = (rows[i - (i % ROW) + (LANES[i % ROW] ?? 0)] ?? 0) ^ 0xff
  return out.subarray(offset - first, offset - first + TABLE_BYTES)
}

/**
 * The tables of a firmware file for the E-PM2 (Olympus's 1.6 or an EPM2Mod build), or null when the file does not
 * hold them: any other file, another camera, another version. `sha256` is the checksum the tables must have.
 */
export async function tablesOfFirmware(file: Blob, sha256 = TABLES_SHA256): Promise<FirmwareTables | null> {
  const bytes = new Uint8Array(2 * TABLE_BYTES)
  bytes.set(await plain(file, OFFSETS[0]), 0)
  bytes.set(await plain(file, OFFSETS[1]), TABLE_BYTES)
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  if (Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('') !== sha256) return null
  const view = new DataView(bytes.buffer)
  const table = (at: number) => Array.from({ length: TABLE_BYTES / 2 }, (_, i) => view.getUint16(at + 2 * i, true))
  return { base: table(0), identity: table(TABLE_BYTES) }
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
    return (await request((await store('readonly')).get(KEY) as IDBRequest<FirmwareTables | undefined>)) ?? null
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
