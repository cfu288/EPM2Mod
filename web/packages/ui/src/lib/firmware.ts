// Which firmware a look pack is made for, as one reducer for the website and the installer, and what each firmware
// reads (experiments/2026-12-31-look-versions/NOTES.md, section 4). cli/src/epm2mod/looks/records.py has the same rule.
import releases from 'virtual:released-firmware'

export interface Firmware {
  /** The version that the camera's Firmware screen shows, for example 2026.12.29. */
  label: string
  /** What it reads from a look pack: 1 for the first releases, 2 with Natural's color table, 0 for too old. */
  level: number
}

/** The final releases, oldest first. */
export const released: readonly Firmware[] = releases

export interface Version {
  /** The version read from the camera or selected by the user, null for neither. */
  label: string | null
  from: 'camera' | 'oldest' | 'user' | null
  /** The last reading of the camera: null for no camera, '' for a firmware that gives no version. */
  camera: string | null
}

export type VersionAction =
  | { type: 'camera'; label: string | null }
  | { type: 'choose'; label: string }
  /** Firmware was written to a card: what was known about the camera no longer holds. */
  | { type: 'flashed' }

export const initialVersion: Version = { label: null, from: null, camera: null }

export function reduceVersion(state: Version, action: VersionAction): Version {
  switch (action.type) {
    case 'camera':
      // the page asks every few seconds: only a new reading replaces the user's choice, and an unplugged camera keeps its version
      if (action.label === state.camera) return state
      if (action.label) return { label: action.label, from: 'camera', camera: action.label }
      // no version: Olympus's firmware or a release before 2026.12.29. Every release reads a pack for the first one
      if (action.label === '' && state.from !== 'user')
        return { label: released[0]?.label ?? null, from: 'oldest', camera: '' }
      return { ...state, camera: action.label }
    case 'choose':
      return { ...state, label: action.label, from: 'user' }
    case 'flashed':
      return { ...state, label: null, from: null }
  }
}

/** Whether the camera is known to run EPM2Mod: it gave its version, in this session and since the last install. */
export const runsEpm2mod = (version: Version) => Boolean(version.camera) || version.from === 'camera'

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

/**
 * The firmware that the look pack is made for, and where it comes from: the camera (`oldest`: it gave no version) or the user, else the update file on the card
 * (`card`), else the newest version.
 */
export function chosenFirmware(
  version: Version,
  card?: string | null,
  own?: Firmware,
): Firmware & { from: 'camera' | 'oldest' | 'user' | 'card' | 'newest' } {
  if (version.label !== null && version.from) return { ...firmwareOf(version.label, own), from: version.from }
  if (card) return { ...firmwareOf(card, own), from: 'card' }
  return { ...firmwareOf(versions(own)[0] ?? '', own), from: 'newest' }
}
