import { useEffect, useReducer, useRef, type PointerEvent } from 'react'
import { ChevronLeftIcon, ChevronRightIcon } from '@heroicons/react/20/solid'
import { FLASH_STEPS, flashStep } from '../lib/flashSteps'
import { FlashDrawing } from './FlashDrawing'

/** The step to start again from when the camera starts normally. */
const HOLD_OK = FLASH_STEPS.findIndex((s) => s.id === 'hold-ok')
/** The step where a missed start shows: ON/OFF is pressed and the lamp should light. */
const MISSED = new Set(['power-on'])
const SWIPE = 40 // px of a horizontal drag that turns the step

const arrow =
  'border-ink hover:bg-ink focus-visible:outline-ink disabled:border-rule disabled:text-rule inline-flex size-10 items-center justify-center border hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:hover:bg-transparent'

/** The flash on the camera, one step at a time: a drawing and its sentence, with arrows, dots, the arrow keys and
 * swipes to move. */
export function FlashSteps() {
  const [index, dispatch] = useReducer(flashStep, 0)
  const start = useRef<number | null>(null)
  const root = useRef<HTMLElement>(null)

  // the arrow keys turn the step while focus is in the carousel
  useEffect(() => {
    const el = root.current
    if (!el) return
    const key = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const type = event.key === 'ArrowLeft' ? 'prev' : event.key === 'ArrowRight' ? 'next' : null
      if (!type) return
      event.preventDefault()
      dispatch({ type })
    }
    el.addEventListener('keydown', key)
    return () => {
      el.removeEventListener('keydown', key)
    }
  }, [])
  const step = FLASH_STEPS[index] ?? FLASH_STEPS[0]
  if (!step) return null
  const last = FLASH_STEPS.length - 1
  const missed = MISSED.has(step.id)

  const onPointerUp = (event: PointerEvent) => {
    if (start.current === null) return
    const dx = event.clientX - start.current
    start.current = null
    if (Math.abs(dx) >= SWIPE) dispatch({ type: dx < 0 ? 'next' : 'prev' })
  }

  return (
    <section
      aria-roledescription="carousel"
      aria-label="Flash steps"
      ref={root}
      className="border-rule space-y-3 border p-3 sm:p-4"
    >
      <p className="text-sm font-bold">Read all seven slides first: from slide 3 on, your hands are on the camera.</p>
      <div
        aria-live="polite"
        className="touch-pan-y select-none"
        onPointerDown={(event) => {
          start.current = event.clientX
        }}
        onPointerUp={onPointerUp}
        onPointerCancel={() => {
          start.current = null
        }}
      >
        <figure aria-roledescription="slide" aria-label={`Slide ${String(index + 1)} of ${String(last + 1)}`}>
          <div className="mx-auto max-w-md">
            <FlashDrawing step={step} />
          </div>
          <figcaption className="mt-2 min-h-18">
            <span className="mr-2 text-sm font-bold">
              {index + 1}/{last + 1}
            </span>
            {step.text}
          </figcaption>
        </figure>
      </div>
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          className={arrow}
          aria-label="Previous slide"
          disabled={index === 0}
          onClick={() => {
            dispatch({ type: 'prev' })
          }}
        >
          <ChevronLeftIcon aria-hidden="true" className="size-5" />
        </button>
        <div className="flex">
          {FLASH_STEPS.map((s, i) => (
            <button
              key={s.id}
              type="button"
              aria-label={`Slide ${String(i + 1)}: ${s.text}`}
              aria-current={i === index ? 'step' : undefined}
              className="group flex size-8 items-center justify-center focus-visible:outline-2 focus-visible:outline-offset-[-2px]"
              onClick={() => {
                dispatch({ type: 'go', index: i })
              }}
            >
              <span
                aria-hidden="true"
                className={`border-ink size-2.5 rounded-full border ${i === index ? 'bg-ink' : 'group-hover:bg-muted bg-white'}`}
              />
            </button>
          ))}
        </div>
        <button
          type="button"
          className={arrow}
          aria-label="Next slide"
          disabled={index === last}
          onClick={() => {
            dispatch({ type: 'next' })
          }}
        >
          <ChevronRightIcon aria-hidden="true" className="size-5" />
        </button>
      </div>
      {/* the note keeps its place on the other slides, so the page does not move when it shows */}
      <p className={`text-sm ${missed ? '' : 'invisible'}`} aria-hidden={!missed}>
        If the screen comes on and the lamp stays off, press ON/OFF to turn the camera off and{' '}
        <button
          type="button"
          className="hover:text-ink underline"
          onClick={() => {
            dispatch({ type: 'go', index: HOLD_OK })
          }}
        >
          go back to slide {HOLD_OK + 1}/{FLASH_STEPS.length} (Hold OK)
        </button>
        . Keep OK held while you press ON/OFF.
      </p>
    </section>
  )
}
