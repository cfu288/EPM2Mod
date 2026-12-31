import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import type { Plugin } from 'vite'

const ID = 'virtual:released-firmware'
const SCRIPT = fileURLToPath(new URL('../../scripts/released_firmware.py', import.meta.url))

/** The final releases, read from their tags while a page is built. A build without the tags fails. */
export const releasedFirmware = (): Plugin => ({
  name: 'released-firmware',
  resolveId: (id) => (id === ID ? `\0${ID}` : undefined),
  load: (id) =>
    id === `\0${ID}` ? `export default ${execFileSync('python3', [SCRIPT], { encoding: 'utf8' })}` : undefined,
})
