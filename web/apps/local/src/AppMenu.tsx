// The header's menu (experiments/2026-12-17-app-menu/DESIGN.md): every tool, the current one checked, then Help and
// Home, and Start the menu bar app while it is not running. A WAI-ARIA menu button: arrow keys move, Escape closes
// and gives the focus back.
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { Bars3Icon, CheckIcon } from '@heroicons/react/20/solid'
import { TOOL_TITLES, type Tool } from './mode'

const item = 'flex w-full items-center gap-x-2 px-3 py-2 text-left hover:bg-rule focus:bg-rule focus:outline-none'

export function AppMenu(props: {
  tools: Tool[]
  current: Tool
  /** The menu can take the user elsewhere; false while the firmware is written. */
  canLeave: boolean
  /** Home can go back to the first screen; undefined where there is none. */
  startOver?: boolean
  help: string
  onOpen: (tool: Tool) => void
  onStartOver: () => void
  /** The webcam is set up and its menu bar app is not running: the menu offers to start it. */
  onStartMenubar?: () => void
}) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const button = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const items = () => Array.from(menu.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? [])

  const close = (focus: boolean) => {
    setOpen(false)
    if (focus) button.current?.focus()
  }

  // the focus goes to the checked tool when the menu opens; a click elsewhere closes it
  useEffect(() => {
    if (!open) return
    menu.current?.querySelector<HTMLElement>('[aria-checked="true"]')?.focus()
    const outside = (event: MouseEvent) => {
      const target = event.target as Node
      if (!menu.current?.contains(target) && !button.current?.contains(target)) setOpen(false)
    }
    document.addEventListener('mousedown', outside)
    return () => {
      document.removeEventListener('mousedown', outside)
    }
  }, [open])

  const onKey = (event: KeyboardEvent) => {
    const all = items()
    const at = all.indexOf(document.activeElement as HTMLElement)
    const move = { ArrowDown: 1, ArrowUp: -1 }[event.key]
    if (move !== undefined) {
      event.preventDefault()
      all[(at + move + all.length) % all.length]?.focus()
    } else if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault()
      ;(event.key === 'Home' ? all[0] : all[all.length - 1])?.focus()
    } else if (event.key === 'Escape') {
      event.preventDefault()
      close(true)
    } else if (event.key === 'Tab') close(false)
  }

  const disabled = !props.canLeave
  return (
    <div className="relative">
      <button
        ref={button}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => {
          setOpen(!open)
        }}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown') {
            event.preventDefault()
            setOpen(true)
          }
        }}
        className="btn -ml-2 px-2 py-1"
      >
        <Bars3Icon aria-hidden="true" className="size-6" />
        <span className="sr-only">Menu</span>
      </button>
      {open && (
        <div
          ref={menu}
          id={id}
          role="menu"
          aria-label="Menu"
          tabIndex={-1}
          onKeyDown={onKey}
          className="border-ink absolute top-full left-0 z-30 mt-2 w-72 max-w-[calc(100vw-2rem)] border bg-white py-1 shadow-lg"
        >
          {disabled && (
            <p role="none" className="text-ink-soft px-3 py-2 text-sm">
              Writing, please wait. You can change tools when it is done.
            </p>
          )}
          {props.tools.map((tool) => {
            const checked = tool === props.current
            const off = disabled && !checked
            return (
              <button
                key={tool}
                type="button"
                role="menuitemradio"
                aria-checked={checked}
                aria-disabled={off || undefined}
                tabIndex={-1}
                onClick={() => {
                  if (off) return
                  close(false)
                  props.onOpen(tool)
                }}
                className={`${item} ${off ? 'text-muted cursor-not-allowed' : ''} ${checked ? 'font-bold' : ''}`}
              >
                <span aria-hidden="true" className="inline-flex w-4 justify-center">
                  {checked && <CheckIcon className="size-4" />}
                </span>
                {TOOL_TITLES[tool]}
              </button>
            )
          })}
          <div role="separator" className="border-rule my-1 border-t" />
          <a
            role="menuitem"
            tabIndex={-1}
            href={props.help}
            target="_blank"
            rel="noreferrer"
            onClick={() => {
              close(false)
            }}
            className={item}
          >
            <span aria-hidden="true" className="w-4" />
            Help
          </a>
          {props.startOver !== undefined && (
            <button
              type="button"
              role="menuitem"
              tabIndex={-1}
              aria-disabled={!props.startOver || undefined}
              onClick={() => {
                if (!props.startOver) return
                close(false)
                props.onStartOver()
              }}
              className={`${item} ${props.startOver ? '' : 'text-muted cursor-not-allowed'}`}
            >
              <span aria-hidden="true" className="w-4" />
              Home
            </button>
          )}
          {props.onStartMenubar && (
            <button
              type="button"
              role="menuitem"
              tabIndex={-1}
              onClick={() => {
                close(false)
                props.onStartMenubar?.()
              }}
              className={item}
            >
              <span aria-hidden="true" className="w-4" />
              Start the menu bar app
            </button>
          )}
        </div>
      )}
    </div>
  )
}
