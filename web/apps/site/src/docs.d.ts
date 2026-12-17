/** The Docs pages, rendered from the repository's Markdown at build time (docs.ts next to vite.config.ts). */
declare module 'virtual:docs' {
  const docs: {
    /** The page path under docs/, for example `guide/webcam`. */
    path: string
    section: 'user' | 'developer'
    title: string
    /** The page HTML. */
    load: () => Promise<{ default: string }>
  }[]
  export default docs
}
