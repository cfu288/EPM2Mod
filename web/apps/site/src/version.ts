import { useReducer } from 'react'
import { chosenFirmware, initialVersion, reduceVersion, released, type Firmware } from '@epm2mod/ui'

/** The localStorage key of the version that the reader selected. */
const VERSION = 'epm2mod-camera-firmware'

/** The selected version from the last visit, when the list still has it. */
function stored() {
  try {
    const label = localStorage.getItem(VERSION)
    if (label && released.some((f) => f.label === label))
      return reduceVersion(initialVersion, { type: 'choose', label })
  } catch {
    // blocked storage: the newest version
  }
  return initialVersion
}

/** The camera's firmware that the page is for, the newest release until the reader selects another, and a function to select one. */
export function useVersion(): [Firmware, (label: string) => void] {
  const [version, dispatch] = useReducer(reduceVersion, null, stored)
  const choose = (label: string) => {
    dispatch({ type: 'choose', label })
    try {
      localStorage.setItem(VERSION, label)
    } catch {
      // blocked storage: the choice lasts until the page closes
    }
  }
  return [chosenFirmware(version), choose]
}
