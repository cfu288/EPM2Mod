// The versions of EPM2Mod and what each one reads from a look pack (experiments/2026-12-31-look-versions/NOTES.md, section 4).
// cli/src/epm2mod/looks/records.py has the same rule.
import releases from 'virtual:released-firmware'

export interface Firmware {
  /** The version that the camera's Firmware screen shows, for example 2026.12.29. */
  label: string
  /** What it reads from a look pack: 1 for the first releases, 2 with Natural's color table, 0 for too old. */
  level: number
}

/** The final releases, oldest first. */
export const released: readonly Firmware[] = releases

/** The releases with the installer's own build, `own`, oldest first. */
const known = (own?: Firmware) =>
  [...released.filter((f) => f.label !== own?.label), ...(own ? [own] : [])].sort((a, b) =>
    a.label < b.label ? -1 : 1,
  )

/** The firmware of a version. One that is not known reads what the newest known one before it reads. */
export function firmwareOf(label: string, own?: Firmware): Firmware {
  const old = label < (released[0]?.label ?? '')
  return {
    label,
    level: old
      ? 0
      : (known(own)
          .filter((f) => f.label <= label)
          .at(-1)?.level ?? 0),
  }
}

/** The versions to select, newest first; `also` is one that is in use and not in the list. */
export const versions = (own?: Firmware, also?: string): string[] =>
  [...new Set([...known(own).map((f) => f.label), ...(also ? [also] : [])])].sort().reverse()
