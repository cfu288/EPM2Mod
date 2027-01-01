import type { FirmwareTables } from '../lib/lut/model'

/** Made-up tables for tests, in place of the camera's (Olympus's data, never committed): a 2.2 gamma to 10 bits a straight line, and a 12-region table without a region. */
export const SYNTHETIC_TABLES: FirmwareTables = {
  base: Array.from({ length: 256 }, (_, i) => Math.round(1023 * (i / 255) ** (1 / 2.2))),
  identity: Array.from({ length: 256 }, (_, i) => 4 * i),
  regions: Array<number>(1514).fill(0),
}
