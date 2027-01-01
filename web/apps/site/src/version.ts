import { useState } from 'react'
import { firmwareOf, released, type Firmware } from '@epm2mod/ui'

/** The localStorage key of the version that the reader selected. */
const VERSION = 'epm2mod-camera-firmware'
const newest = released.at(-1)?.label ?? ''

/** The selected version from the last visit, when the list still has it. */
function stored() {
  try {
    const label = localStorage.getItem(VERSION)
    if (label && released.some((f) => f.label === label)) return label
  } catch {
    // blocked storage: the newest version
  }
  return newest
}

/** The camera's firmware that the page is for, the newest release until the reader selects another, and a function to select one. */
export function useVersion(): [Firmware, (label: string) => void] {
  const [label, setLabel] = useState(stored)
  const choose = (chosen: string) => {
    setLabel(chosen)
    try {
      // a reader on the newest version stays on the newest one after the next release
      if (chosen === newest) localStorage.removeItem(VERSION)
      else localStorage.setItem(VERSION, chosen)
    } catch {
      // blocked storage: the choice lasts until the page closes
    }
  }
  return [firmwareOf(label), choose]
}
