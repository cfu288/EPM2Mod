import { useId } from 'react'
import { versions } from '../lib/firmware'
import { FIRMWARE_PATH } from '../lib/flashSteps'

/** One line that names the version of EPM2Mod that a look pack is for. It opens to select an older one. */
export function FirmwareSelect({ label, onChoose }: { label: string; onChoose: (label: string) => void }) {
  const id = useId()
  const all = versions(undefined, label)
  return (
    <details className="max-w-xl text-sm">
      <summary className="cursor-pointer">
        For cameras with EPM2Mod {label}
        {label === all[0] && ' (newest)'}. <span className="underline">Is yours older?</span>
      </summary>
      <div className="mt-3 space-y-2">
        <label htmlFor={id} className="block font-bold">
          EPM2Mod on your camera
        </label>
        <select
          id={id}
          value={label}
          aria-describedby={`${id}-hint`}
          onChange={(event) => {
            onChoose(event.target.value)
          }}
          className="border-ink w-full max-w-sm border bg-white px-2 py-2"
        >
          {all.map((version, i) => (
            <option key={version} value={version}>
              EPM2Mod {version}
              {i === 0 && ' (newest)'}
            </option>
          ))}
        </select>
        <p id={`${id}-hint`} className="text-ink-soft">
          To see it on the camera, go to {FIRMWARE_PATH}. If the list does not have your date, select the closest one
          before it.
        </p>
      </div>
    </details>
  )
}
