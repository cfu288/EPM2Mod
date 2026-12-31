import '@testing-library/jest-dom/vitest'

// a fixed list, so that the tests need no release tags and the next release changes none of them
vi.mock('virtual:released-firmware', () => ({
  default: ['2026.11.30', '2026.12.11', '2026.12.29'].map((label) => ({ label, level: 1 })),
}))

// jsdom has no ResizeObserver; dnd-kit measures its drop targets with one
class ResizeObserverStub {
  observe() {
    /* no layout in jsdom */
  }
  unobserve() {
    /* no layout in jsdom */
  }
  disconnect() {
    /* no layout in jsdom */
  }
}
if (!('ResizeObserver' in globalThis)) Object.assign(globalThis, { ResizeObserver: ResizeObserverStub })
