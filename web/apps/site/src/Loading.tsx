import { Drawing } from './Drawing'

/** The home page's drawing with its hover animation running, while a page or a tool loads. */
export function Loading() {
  return (
    <div role="status" className="loading mx-auto max-w-xs px-4 py-16 text-center">
      <div aria-hidden="true">
        <Drawing />
      </div>
      <p className="text-muted mt-4 text-sm">Loading…</p>
    </div>
  )
}

/** Shown when a page's file did not arrive: the connection dropped, or the site was updated since it was opened. */
export function LoadFailed() {
  return (
    <div role="alert" className="mx-auto max-w-4xl px-4 py-12 sm:px-6 lg:px-8">
      <h1 className="font-display text-4xl font-extrabold tracking-tight">This page didn&apos;t load</h1>
      <p className="mt-4">Check your internet connection, then reload the page.</p>
      <button
        type="button"
        onClick={() => {
          window.location.reload()
        }}
        className="btn bg-ink hover:text-ink mt-6 px-6 py-3 text-white hover:bg-white"
      >
        Reload
      </button>
    </div>
  )
}
