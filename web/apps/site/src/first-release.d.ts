declare module 'virtual:first-release' {
  /** The final release that first had a feature, by its guide, or a later menu item, by its name (firstRelease.ts). A feature that no release has is not in it. */
  const first: Partial<Record<string, string>>
  export default first
}
