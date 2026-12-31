import { TABLES_SHA256, tablesOfFirmware } from './firmwareFile'

// The container's scramble (cli/src/epm2mod/container.py), written out here so that the test does not share the reader's code.
const LANES = [1, 3, 0, 2, 6, 4, 7, 5, 11, 10, 9, 8, 13, 14, 12, 15]
const BASE = 0x7e74e9bc - 0x7e421020
const IDENTITY = 0x7e75b8f0 - 0x7e421020
const REGIONS = 0x7e76c3c8 - 0x7e421020

/** A made-up firmware file: a header, then a scrambled payload that holds the three given tables. No Olympus data. */
async function container(base: number[], identity: number[], regions: number[]) {
  const payload = new Uint8Array(REGIONS + 3028 + 16 - ((REGIONS + 3028) % 16)).map((_, i) => (i * 7) & 0xff)
  const words = new DataView(payload.buffer)
  base.forEach((v, i) => {
    words.setUint16(BASE + 2 * i, v, true)
  })
  identity.forEach((v, i) => {
    words.setUint16(IDENTITY + 2 * i, v, true)
  })
  regions.forEach((v, i) => {
    words.setUint16(REGIONS + 2 * i, v, true)
  })
  const file = new Uint8Array(32 + payload.length)
  file.set([0x4f, 0x45]) // 'OE'
  for (let i = 0; i < payload.length; i++) file[32 + i - (i % 16) + (LANES[i % 16] ?? 0)] = (payload[i] ?? 0) ^ 0xff
  const plain = Uint8Array.from([
    ...payload.subarray(BASE, BASE + 512),
    ...payload.subarray(IDENTITY, IDENTITY + 512),
    ...payload.subarray(REGIONS, REGIONS + 3028),
  ])
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', plain))
  return { file: new Blob([file]), sha256: Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('') }
}

const base = Array.from({ length: 256 }, (_, i) => (i * 257) & 0xffff)
const identity = Array.from({ length: 256 }, (_, i) => i * 16)
const regions = Array.from({ length: 1514 }, (_, i) => (i * 41) & 0xffff)

describe('the tables of a firmware file', () => {
  it('are read from their place in the scrambled first block', async () => {
    const { file, sha256 } = await container(base, identity, regions)
    expect(await tablesOfFirmware(file, sha256)).toEqual({ base, identity, regions })
  })

  it('are refused when they do not have the checksum of the camera’s tables', async () => {
    const { file } = await container(base, identity, regions)
    expect(await tablesOfFirmware(file)).toBeNull()
  })

  it.each([0, 100, 3_332_600])('are not found in a file of %i bytes', async (size) => {
    expect(await tablesOfFirmware(new Blob([new Uint8Array(size)]))).toBeNull()
  })

  // Real firmware files are read in apps/site/e2e/pages.spec.ts, on a computer that has them.
  it('have a SHA-256 as their checksum', () => {
    expect(TABLES_SHA256).toMatch(/^[0-9a-f]{64}$/)
  })
})
