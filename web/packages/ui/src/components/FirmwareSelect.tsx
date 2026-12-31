import { useId, type ReactNode } from 'react'
import { versions, type Firmware } from '../lib/firmware'

/** The version of the camera's firmware that the look pack is made for. `children`: where to find it, or where it was read. */
export function FirmwareSelect({
  label,
  own,
  onChoose,
  children,
}: {
  label: string
  /** The installer's own build. */
  own?: Firmware
  onChoose: (label: string) => void
  children: ReactNode
}) {
  const id = useId()
  const all = versions(own, label)
  return (
    <div className="max-w-xl space-y-2">
      <label htmlFor={id} className="block font-bold">
        Your camera&apos;s firmware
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
      <div id={`${id}-hint`} className="text-ink-soft text-sm">
        {children}
      </div>
    </div>
  )
}
