/**
 * Docs pages and headings that moved: the old page to the page that has its content now, and each old heading id that the
 * new page does not have to `page#id`. A short file that names the new pages stays at a removed page's old path, for
 * links to GitHub. docs.test.ts checks that every target exists.
 */
export const MOVED: Partial<Record<string, { to: string; ids: Partial<Record<string, string>> }>> = {
  'dev/camera-shell': {
    to: 'reference/camera-shell',
    ids: {
      'camera-shell': 'reference/camera-shell',
      'related-pages': 'dev/camera-automation#choose-a-tool',
      'set-up': 'dev/camera-automation#set-up',
      'using-epm2mod-camera': 'dev/commands-camera',
      'camera-run': 'dev/commands-camera#camera-run',
      'camera-snapshot': 'dev/commands-camera#camera-snapshot',
      'camera-diff': 'dev/commands-camera#camera-diff',
      'camera-restore': 'dev/commands-camera#camera-restore',
      'camera-tether': 'dev/commands-camera#camera-tether',
      'camera-agent': 'dev/commands-camera#camera-agent',
      'camera-battery': 'dev/commands-camera#camera-battery',
      'camera-state': 'dev/commands-camera#camera-state',
      'camera-log': 'dev/commands-camera#camera-log',
      'camera-wait': 'dev/commands-camera#camera-wait',
      'camera-usb-mode': 'dev/commands-camera#camera-usb-mode',
      'camera-usb-switch': 'dev/commands-camera#camera-usb-switch',
      'camera-flash': 'dev/commands-camera#camera-flash',
      'camera-webcam': 'dev/commands-camera#camera-webcam',
      'camera-commands': 'dev/commands-camera#camera-commands-1',
      'script-format': 'dev/commands-camera#script-format',
      'when-a-line-stops-responding': 'dev/commands-camera#when-a-line-stops-responding',
      recipes: 'dev/recipes#cable-recipes',
      'snapshot-the-camera-before-and-after-a-flash': 'dev/recipes#save_settings',
      'check-that-a-flash-took': 'dev/recipes#read_build_label',
      'read-the-shutter-count': 'dev/recipes#read_shutter_count',
      'read-a-setting-by-id': 'dev/recipes#read_setting',
      'read-the-lens-identity': 'dev/recipes#read_lens',
      'read-memory-pools': 'dev/recipes#read_memory_pools',
      'dump-a-memory-range': 'dev/recipes#dump_memory',
      'check-that-the-card-is-idle': 'dev/recipes#wait_card_idle',
      'evidence-labels': 'reference/camera-shell#how-to-read-the-entries',
      'what-works-over-usb': 'reference/camera-shell#what-works-in-usb-mode-storage',
      architecture: 'reference/camera-shell#how-the-shell-works',
      'command-reference': 'reference/camera-shell#commands',
    },
  },
  'reference/camera-api': {
    to: 'reference/camera-shell',
    ids: {
      'camera-api-reference': 'reference/camera-shell',
      'first-example': 'dev/camera-automation#read-your-first-setting',
      'which-page-to-use': 'dev/camera-automation#choose-a-tool',
      'shell-commands': 'reference/camera-shell#commands',
      'the-settings-table': 'reference/camera-shell#columns-of-the-settings-table',
      'camera-snapshot-and-camera-diff': 'dev/commands-camera#camera-snapshot',
      'usb-script-steps': 'dev/commands-camera#script-format',
      'card-script-steps': 'dev/camera-scripts#reference',
      operations: 'dev/camera-scripts#compiled-operations',
      checks: 'dev/camera-scripts#checks',
    },
  },
  'dev/camera-scripts': {
    to: 'dev/camera-scripts',
    ids: { 'related-pages': 'dev/camera-automation#choose-a-tool' },
  },
  'dev/recipes': { to: 'dev/recipes', ids: { 'two-routes': 'dev/camera-automation#choose-a-tool' } },
}

/** Where the Docs page `path` (`dev/camera-shell`) with `hash` (`#set-up`, or empty) is now; undefined if it did not move. */
export function moved(path: string, hash: string): string | undefined {
  const page = MOVED[path]
  if (!page) return undefined
  return page.ids[hash.slice(1)] ?? page.to + hash
}
