import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { FLASH_STEPS, flashStep } from '../lib/flashSteps'
import { FlashSteps } from './FlashSteps'

const last = FLASH_STEPS.length - 1

describe('flashStep', () => {
  it('moves one step and stops at both ends', () => {
    expect(flashStep(0, { type: 'next' })).toBe(1)
    expect(flashStep(0, { type: 'prev' })).toBe(0)
    expect(flashStep(last, { type: 'next' })).toBe(last)
    expect(flashStep(3, { type: 'prev' })).toBe(2)
  })

  it('goes to any step, back two and forward again', () => {
    expect(flashStep(0, { type: 'go', index: 4 })).toBe(4)
    expect(flashStep(flashStep(flashStep(4, { type: 'prev' }), { type: 'prev' }), { type: 'go', index: 4 })).toBe(4)
    expect(flashStep(2, { type: 'go', index: 99 })).toBe(last)
  })
})

describe('FlashSteps', () => {
  const caption = () => screen.getByRole('figure').querySelector('figcaption')?.textContent
  const drawing = () => screen.getByRole('img')

  it('shows the first step with its drawing named for a screen reader', () => {
    render(<FlashSteps />)
    expect(caption()).toContain(FLASH_STEPS[0]?.text)
    expect(drawing()).toHaveAccessibleName(FLASH_STEPS[0]?.alt)
    expect(screen.getByRole('button', { name: 'Previous slide' })).toBeDisabled()
  })

  it('moves with the arrows, the dots and the arrow keys', async () => {
    const user = userEvent.setup()
    render(<FlashSteps />)
    await user.click(screen.getByRole('button', { name: 'Next slide' }))
    expect(caption()).toContain(FLASH_STEPS[1]?.text)
    const dot = screen.getByRole('button', { name: `Slide ${String(last + 1)}: ${FLASH_STEPS[last]?.text ?? ''}` })
    await user.click(dot)
    expect(dot).toHaveAttribute('aria-current', 'step')
    expect(screen.getByRole('button', { name: 'Next slide' })).toBeDisabled()
    await user.keyboard('{ArrowLeft}')
    expect(caption()).toContain(FLASH_STEPS[last - 1]?.text)
    await user.keyboard('{ArrowRight}')
    expect(drawing()).toHaveAccessibleName(FLASH_STEPS[last]?.alt)
  })

  it('shows on each slide only its own text: the lamp tip on the slide after the hold, no credit', async () => {
    const user = userEvent.setup()
    render(<FlashSteps />)
    const hold = FLASH_STEPS.findIndex((s) => s.id === 'hold')
    for (const [i, step] of FLASH_STEPS.entries()) {
      await user.click(screen.getByRole('button', { name: `Slide ${String(i + 1)}: ${step.text}` }))
      const tip =
        i === hold + 1
          ? ' If the screen turns on and the lamp stays off, press ON/OFF, then go back to slide 3/5 and try again.'
          : ''
      expect(caption()).toBe(`${String(i + 1)}/${String(last + 1)}${step.text}${tip}`)
      const region = screen.getByRole('region', { name: 'Flash steps' }).textContent
      expect(region).not.toContain('Camera drawings')
      expect(region.includes('lamp stays off')).toBe(tip !== '')
    }
    await user.click(
      screen.getByRole('button', { name: `Slide ${String(hold + 2)}: ${FLASH_STEPS[hold + 1]?.text ?? ''}` }),
    )
    await user.click(screen.getByRole('button', { name: 'go back to slide 3/5 and try again' }))
    expect(caption()).toContain(FLASH_STEPS[hold]?.text)
  })

  it('moves with a swipe and ignores a short drag', () => {
    render(<FlashSteps />)
    const area = screen.getByRole('figure').parentElement
    if (!area) throw new Error('no swipe area')
    fireEvent.pointerDown(area, { clientX: 200 })
    fireEvent.pointerUp(area, { clientX: 190 })
    expect(caption()).toContain(FLASH_STEPS[0]?.text)
    fireEvent.pointerDown(area, { clientX: 200 })
    fireEvent.pointerUp(area, { clientX: 100 })
    expect(caption()).toContain(FLASH_STEPS[1]?.text)
    fireEvent.pointerDown(area, { clientX: 100 })
    fireEvent.pointerUp(area, { clientX: 200 })
    expect(caption()).toContain(FLASH_STEPS[0]?.text)
  })
})
