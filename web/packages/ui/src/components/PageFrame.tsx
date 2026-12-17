import type { ReactNode } from 'react'

export const REPO = 'https://github.com/cfu288/EPM2Mod'

/** The header, the page's own content and its footer; `menu` sits at the header's left, `actions` at its right. */
export function PageFrame({
  subtitle,
  menu,
  actions,
  footer,
  children,
}: {
  subtitle: string
  menu?: ReactNode
  actions?: ReactNode
  /** Credits, under the page's content. */
  footer?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="min-h-full">
      <header className="border-rule border-b bg-white">
        <div className="mx-auto flex min-h-14 max-w-7xl items-center gap-x-4 px-4 py-2 sm:px-6 lg:px-8">
          {menu}
          {/* on a phone the subtitle goes under the name, so actions keep their place at the right */}
          <div className="flex min-w-0 flex-col sm:flex-row sm:items-baseline sm:gap-x-4">
            <a href={REPO} className="font-display text-xl font-extrabold tracking-tight">
              EPM2Mod
            </a>
            <span className="text-ink-soft text-sm">{subtitle}</span>
          </div>
          {actions && <div className="ml-auto flex items-center gap-x-3 text-right">{actions}</div>}
        </div>
      </header>
      {children}
      {footer && (
        <footer className="border-rule text-muted mx-auto max-w-3xl border-t px-4 py-6 text-xs">{footer}</footer>
      )}
    </div>
  )
}
