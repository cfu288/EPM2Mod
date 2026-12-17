import type { ReactNode } from 'react'

export const REPO = 'https://github.com/cfu288/EPM2Mod'

/** The header and the page's own content; `menu` sits at the header's left, `actions` at its right. */
export function PageFrame({
  subtitle,
  menu,
  actions,
  children,
}: {
  subtitle: string
  menu?: ReactNode
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="min-h-full">
      <header className="border-rule border-b bg-white">
        <div className="mx-auto flex min-h-14 max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2 sm:px-6 lg:px-8">
          {menu}
          <a href={REPO} className="font-display text-xl font-extrabold tracking-tight">
            EPM2Mod
          </a>
          <span className="text-muted text-sm font-light tracking-wider">{subtitle}</span>
          {actions && <div className="ml-auto flex items-center gap-x-3">{actions}</div>}
        </div>
      </header>
      {children}
    </div>
  )
}
