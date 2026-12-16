// The parts of a page that the installer and the tether page share.
import { useId, type ReactNode } from 'react'

export const primary =
  'btn bg-ink hover:text-ink disabled:bg-rule justify-center px-6 py-3 text-base text-white hover:bg-white'
export const secondary = 'btn justify-center px-6 py-3 text-base'

/** One step's page: its title, its content and its buttons. */
export function Step({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <section aria-labelledby="step-title" className="space-y-6">
      <h1
        id="step-title"
        tabIndex={-1}
        className="font-display text-3xl font-extrabold tracking-tight focus:outline-none"
      >
        {title}
      </h1>
      {children}
      {actions && <div className="flex flex-col-reverse gap-3 sm:flex-row sm:flex-wrap sm:justify-end">{actions}</div>}
    </section>
  )
}

/** One choice: a large radio with a title and one line under it, and more content when chosen. */
export function Choice(props: {
  group: string
  title: string
  line?: string
  checked: boolean
  onChoose: () => void
  children?: ReactNode
}) {
  const id = useId()
  return (
    <div className={`border p-4 ${props.checked ? 'border-ink' : 'border-rule'}`}>
      <div className="flex items-start gap-x-3">
        <input
          id={id}
          type="radio"
          name={props.group}
          aria-describedby={props.line ? `${id}-line` : undefined}
          checked={props.checked}
          onChange={props.onChoose}
          className="accent-ink mt-1 size-4"
        />
        <div>
          <label htmlFor={id} className="block cursor-pointer font-bold">
            {props.title}
          </label>
          {props.line && (
            <p id={`${id}-line`} className="text-ink-soft text-sm">
              {props.line}
            </p>
          )}
        </div>
      </div>
      {props.checked && props.children}
    </div>
  )
}
