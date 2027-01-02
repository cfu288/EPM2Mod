import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { choicesOf, lookFile, PRESET, presetSlots, slots } from '@epm2mod/ui'
import App from './App'
import type { HeldLook, Job } from './api'

const BUILD = { name: 'card-looks-4', what: 'Film simulations', sha256: 'ab'.repeat(32), label: '2027.02.01', level: 1 }
const DEFAULT = choicesOf(presetSlots())
const CARD = {
  path: '/media/u/CARD',
  name: 'CARD',
  size: 32e9,
  free: 31e9,
  label: 'CARD, 32.0 GB (31.0 GB free), /media/u/CARD',
  camera: false,
  firmware: null as string | null,
  looks: null as HeldLook[] | null,
}
const OTHER = { ...CARD, path: '/media/u/OTHER', name: 'OTHER', label: 'OTHER' }

async function sha256(bytes: Uint8Array): Promise<string> {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes as BufferSource))
  return Array.from(digest, (b) => b.toString(16).padStart(2, '0')).join('')
}

interface MakeBody {
  firmware: string
  choices: string[]
  card: string | null
  no_stabilizer?: boolean
}

/** Camera steps as `epm2mod serve` sends them (cli/src/epm2mod/camera_steps.py), cut to the ones the tests read. */
function cameraSteps(body: MakeBody) {
  const films = body.choices.length > 0
  const first = body.choices[0]?.split('=')
  const art = first
    ? `${first[1] ?? ''} in ART ${(first[0] ?? '').slice(3)}.`
    : 'the Olympus art filters, such as Pop Art.'
  if (body.firmware === 'films')
    return [
      ...(body.card === null
        ? [{ id: 'copy', text: 'Copy EPM2LOOK.BIN from the zip to the top of the SD card.' }]
        : []),
      {
        id: 'eject',
        text: 'Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.',
      },
      { id: 'insert', text: 'Put the card in the camera and switch it on.' },
      { id: 'load-films', text: 'MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK.' },
      { id: 'check-art', text: `Check that MENU → ART shows ${art}` },
    ]
  return [
    ...(body.card === null
      ? [{ id: 'copy', text: `Copy DCOLYMP${films ? ' and EPM2LOOK.BIN' : ''} to the top of the SD card.` }]
      : []),
    {
      id: 'eject',
      text: 'Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.',
    },
    {
      id: 'insert',
      text: 'Open the cover on the bottom of the camera, insert a charged battery and the SD card, and close the cover.',
    },
    {
      id: 'flash',
      text: 'Press and hold OK (the center of the arrow pad). While holding OK, press and hold ON/OFF too. Keep holding both until the orange light on the front stays lit, then let go of both.',
    },
    {
      id: 'wait',
      text: 'Wait 1 to 2 minutes until the light blinks. Do not touch or turn off the camera while the light is lit.',
    },
    { id: 'restart', text: 'Press ON/OFF to turn the camera off, then press it again to turn it back on.' },
    {
      id: 'check-firmware',
      text: 'Find the MENU button at the lower left of the arrow pad. Go to MENU → SETUP → wrench tab → Firmware and check that it reads Body : 1.6.',
    },
    ...(films ? [{ id: 'load-films', text: 'MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK.' }] : []),
    { id: 'check-art', text: `Check that MENU → ART shows ${art}` },
  ]
}

/** A fake `epm2mod serve`: it records the calls to /api/make and ends each job at once. */
function server(cards = [CARD]) {
  const made: unknown[] = []
  let job: Job | null = null
  const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      expect(new Headers(init?.headers).get('X-EPM2-Token')).toBe('secret')
      if (path === '/api/build') return reply(BUILD)
      if (path === '/api/cards') return reply(cards)
      if (path === '/api/job') return reply(job)
      if (path === '/api/quit') return reply({ ok: true })
      if (path === '/api/make') {
        const body = JSON.parse(init?.body as string) as MakeBody
        made.push(body)
        const firmware = body.firmware as Job['firmware']
        const files = [
          ...(firmware === 'films' ? [] : ['DCOLYMP/E1019999.BIN']),
          ...(body.choices.length ? ['EPM2LOOK.BIN'] : []),
        ]
        const steps = { epm2mod: 5, original: 2, films: 1 }[firmware]
        job = {
          job: made.length,
          firmware,
          lines: ['1/5 stock firmware: ok'],
          step: steps,
          steps,
          done: true,
          error: null,
          sha256: BUILD.sha256,
          card: body.card,
          no_stabilizer: body.no_stabilizer === true,
          files,
          camera_steps: cameraSteps(body),
          slots: body.choices.map((choice, index) => ({
            art: index + 1,
            entry: slots[index]?.entry ?? '',
            film: choice.endsWith('=olympus') ? null : (choice.split('=')[1] ?? null),
          })),
        }
        return reply(job)
      }
      return Promise.resolve(new Response('{"error":"no such call"}', { status: 404 }))
    }),
  )
  return made
}

beforeEach(() => {
  window.location.hash = '#token=secret'
  sessionStorage.clear()
})
afterEach(() => {
  vi.unstubAllGlobals()
})

async function next(user: ReturnType<typeof userEvent.setup>) {
  await waitFor(() => {
    expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled()
  })
  await user.click(screen.getByRole('button', { name: 'Next' }))
}

describe('the local app', () => {
  it('writes EPM2Mod with the default films to the card', async () => {
    const made = server()
    const user = userEvent.setup()
    render(<App />)
    // no webcam here: the installer opens at once, with no chooser for Home to go back to
    expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
    await waitFor(() => {
      expect(document.title).toBe('EPM2Mod Install or update firmware')
    })
    await user.click(screen.getByRole('button', { name: 'Menu' }))
    expect(screen.queryByRole('menuitem', { name: 'Home' })).toBeNull()
    await user.keyboard('{Escape}')
    await waitFor(() => {
      expect(screen.getByRole('combobox', { name: 'Card' })).toHaveValue(CARD.path)
    })
    await next(user)
    expect(screen.getByRole('radio', { name: 'EPM2Mod' })).toBeChecked()
    await next(user)
    expect(screen.getByRole('heading', { name: 'Add film simulations?' })).toBeInTheDocument()
    expect(screen.getByText(/derived from/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add film simulations' }))
    expect(made).toEqual([{ firmware: 'epm2mod', choices: DEFAULT, card: CARD.path, no_stabilizer: false }])
    expect(await screen.findByRole('heading', { name: 'Install on the camera' })).toBeInTheDocument()
    const steps = await screen.findByRole('list', { name: 'Install steps' })
    // the flash steps are the slides, in place of their lines of text
    expect(await within(steps).findByRole('region', { name: 'Flash steps' })).toBeInTheDocument()
    expect(steps).not.toHaveTextContent('Keep both held until')
    expect(steps).toHaveTextContent('Firmware and check that it reads Body : 1.6.')
    expect(steps).toHaveTextContent('MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK.')
    expect(steps).toHaveTextContent('Check that MENU → ART shows portra-400 in ART 1.')
    expect(steps).not.toHaveTextContent('Copy')
    expect(screen.queryByText(/derived from/)).toBeNull()
    const close = vi.spyOn(window, 'close').mockImplementation(() => undefined)
    await user.click(screen.getByRole('button', { name: 'Close the installer' }))
    expect(await screen.findByRole('heading', { name: 'Installation complete' })).toBeInTheDocument()
    expect(close).toHaveBeenCalledOnce()
  })

  const toFilms = async (user: ReturnType<typeof userEvent.setup>) => {
    await next(user)
    await next(user)
  }
  /** The defaults with an own LUT in ART 2. */
  const held = DEFAULT.map((choice, i): HeldLook => {
    const id = choice.split('=')[1] ?? ''
    return i === 1
      ? { film: 'My LUT', choice: 'own-1', record: btoa('\0'.repeat(1708)), revision: 0, newest: 0 }
      : { film: id, choice: id, record: null, revision: 1, newest: 1 }
  })

  /** The same, with a newer version of ART 1. */
  const older = held.map((look, i) => (i === 0 ? { ...look, newest: 2 } : look))

  it('shows each newer version, and Update writes the list', async () => {
    const made = server([{ ...CARD, looks: older }])
    const user = userEvent.setup()
    render(<App />)
    await toFilms(user)
    expect(screen.getByRole('heading', { name: 'Update your film simulations?' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'On your SD card' })).toHaveTextContent('v1 → v2')
    expect(screen.getAllByText(/→ v/)).toHaveLength(1)
    await user.click(screen.getByRole('button', { name: 'Update' }))
    expect((made as MakeBody[])[0]?.choices).toEqual(DEFAULT.map((choice, i) => (i === 1 ? 'ART2=own-1' : choice)))
  })

  it('offers no update when every version is the newest', async () => {
    const made = server([{ ...CARD, looks: held }])
    const user = userEvent.setup()
    render(<App />)
    await toFilms(user)
    expect(screen.getByRole('heading', { name: 'Your film simulations are up to date' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Update' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Keep current' }))
    expect(made).toMatchObject([{ choices: [] }])
  })

  it('creates a new list from the defaults, and edits the card list after that', async () => {
    server([{ ...CARD, looks: held }])
    const user = userEvent.setup()
    render(<App />)
    await toFilms(user)
    await user.click(screen.getByRole('button', { name: 'create a new one' }))
    expect(screen.queryByRole('button', { name: 'Move ART 2, My LUT' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Back' }))
    await user.click(screen.getByRole('button', { name: 'edit this list' }))
    expect(screen.getByRole('button', { name: 'Move ART 2, My LUT' })).toBeInTheDocument()
  })

  it('starts from the look pack on the card, and carries an own LUT over', async () => {
    const made = server([{ ...CARD, looks: older }])
    const user = userEvent.setup()
    render(<App />)
    await toFilms(user)
    expect(screen.getByRole('heading', { name: 'Update your film simulations?' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'On your SD card' })).toHaveTextContent('ART 2My LUT')
    await user.click(screen.getByRole('button', { name: 'edit this list' }))
    await user.click(screen.getByRole('button', { name: 'Move ART 2, My LUT' }))
    await user.click(screen.getByRole('button', { name: 'Back' }))
    await user.click(screen.getByRole('button', { name: 'Update' }))
    expect((made as MakeBody[])[0]?.choices[1]).toBe('ART2=own-1')
  })

  it('Skip writes no film simulations, and a reload comes back to the Install step until Home', async () => {
    const made = server([{ ...CARD, looks: held }])
    const user = userEvent.setup()
    const page = render(<App />)
    await toFilms(user)
    await user.click(screen.getByRole('button', { name: 'Keep current' }))
    expect(made).toMatchObject([{ firmware: 'epm2mod', choices: [] }])
    expect(await screen.findByText(/Film simulations already in your camera keep working/)).toHaveTextContent(
      'has not changed',
    )
    page.unmount()
    const again = render(<App />)
    expect(await screen.findByRole('heading', { name: 'Install on the camera' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Home' }))
    again.unmount()
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  })

  it('a pulled card stops the build and keeps the list', async () => {
    const cards = [{ ...CARD, looks: held }]
    server(cards)
    const user = userEvent.setup()
    render(<App />)
    await toFilms(user)
    const card = cards.pop()
    expect(await screen.findByText('Put the SD card back to continue.', {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Keep current' })).toBeDisabled()
    expect(screen.getByRole('region', { name: 'On your SD card' })).toHaveTextContent('My LUT')
    if (card) cards.push(card)
    await waitFor(
      () => {
        expect(screen.getByRole('button', { name: 'Keep current' })).toBeEnabled()
      },
      { timeout: 3000 },
    )
  })

  it('writes only the film simulations, for a camera that runs EPM2Mod', async () => {
    const made = server()
    const user = userEvent.setup()
    render(<App />)
    await next(user)
    await user.click(screen.getByRole('radio', { name: 'Film simulations only' }))
    expect(screen.getByRole('navigation', { name: 'Steps' })).toHaveTextContent('Load')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('heading', { name: 'Choose the film simulations' })).toBeInTheDocument()
    expect(screen.getByText('When you load this list on the camera, it replaces the ART menu.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove Kodak Gold 200 from ART 2' }))
    await user.click(screen.getByRole('button', { name: /^Add Fujifilm C200 to ART/ }))
    await user.click(screen.getByRole('button', { name: 'Write to SD card' }))
    await waitFor(() => {
      expect(made).toHaveLength(1)
    })
    const [first] = made as MakeBody[]
    expect([first?.firmware, first?.card, first?.choices[1]]).toEqual(['films', CARD.path, 'ART2=c200'])
    expect(await screen.findByRole('heading', { name: 'Load on the camera' })).toBeInTheDocument()
    expect(screen.getByText('The film simulations are on the SD card.')).toBeInTheDocument()
    expect(await screen.findByRole('list', { name: 'Install steps' })).toHaveTextContent('Load Looks → Load → OK.')
    expect(screen.getByText(/If there is no Load Looks row, install EPM2Mod first./)).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Flash steps' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Home' }))
    await next(user)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Back' }))
    expect(screen.getByRole('heading', { name: 'Choose what to install' })).toBeInTheDocument()
  })

  it('writes EPM2Mod for a broken image stabilizer from Other options', async () => {
    const made = server()
    const user = userEvent.setup()
    render(<App />)
    await next(user)
    const option = screen.getByRole('checkbox', { name: 'Disable IBIS' })
    expect(option).not.toBeVisible() // Other options is closed
    expect(screen.getByText('Disable IBIS', { selector: 'p' })).toBeInTheDocument()
    await user.click(screen.getByText('Other options'))
    await user.click(option)
    // collapsed again, the summary still says the option is on
    await user.click(screen.getByText('Other options: IBIS disabled'))
    expect(screen.getByRole('checkbox', { name: 'Disable IBIS' })).not.toBeVisible()
    // another firmware and back: the tick stays
    await user.click(screen.getByRole('radio', { name: 'Film simulations only' }))
    await user.click(screen.getByRole('radio', { name: 'EPM2Mod' }))
    expect(screen.getByRole('checkbox', { name: 'Disable IBIS' })).toBeChecked()
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Back' }))
    // back on the step, the chosen option is in view
    expect(screen.getByRole('checkbox', { name: 'Disable IBIS' })).toBeVisible()
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Add film simulations' }))
    expect(made).toEqual([{ firmware: 'epm2mod', choices: DEFAULT, card: CARD.path, no_stabilizer: true }])
    expect(await screen.findByText('EPM2Mod with IBIS disabled is on the SD card.')).toBeInTheDocument()
  })

  it('sends the tick only with the EPM2Mod firmware', async () => {
    const made = server()
    const user = userEvent.setup()
    render(<App />)
    await next(user)
    await user.click(screen.getByText('Other options'))
    await user.click(screen.getByRole('checkbox', { name: 'Disable IBIS' }))
    await user.click(screen.getByRole('radio', { name: 'Olympus original' }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(made).toEqual([{ firmware: 'original', choices: [], card: CARD.path, no_stabilizer: false }])
  })

  it('restores the original firmware without the film step', async () => {
    const made = server()
    const user = userEvent.setup()
    render(<App />)
    await next(user)
    await user.click(screen.getByRole('radio', { name: 'Olympus original' }))
    expect(screen.getByRole('navigation', { name: 'Steps' })).not.toHaveTextContent('Film simulations')
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(made).toEqual([{ firmware: 'original', choices: [], card: CARD.path, no_stabilizer: false }])
    expect(await screen.findByRole('heading', { name: 'Install on the camera' })).toBeInTheDocument()
    expect(await screen.findByRole('list', { name: 'Install steps' })).toHaveTextContent('such as Pop Art')
  })

  it('keeps its default film simulations: the look file of the repository tool', async () => {
    expect(PRESET).toHaveLength(12)
    expect(await sha256(lookFile(presetSlots(), 1))).toBe(
      '6a8e3b8b4e58685f7b73f0a21b840aafffcb3b848264aa8eeae5098251579db8',
    )
  })

  it('chooses a card only when one card is plugged in', async () => {
    const made = server([CARD, OTHER])
    const user = userEvent.setup()
    render(<App />)
    const select = await screen.findByRole('combobox', { name: 'Card' })
    expect(select).toHaveValue('')
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
    await user.selectOptions(select, OTHER.path)
    await next(user)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Add film simulations' }))
    expect(made).toEqual([{ firmware: 'epm2mod', choices: DEFAULT, card: OTHER.path, no_stabilizer: false }])
  })

  it('names each card plainly when none looks like a camera card', async () => {
    server([CARD, OTHER])
    render(<App />)
    const select = await screen.findByRole('combobox', { name: 'Card' })
    expect(Array.from(select.querySelectorAll('option[value^="/"]'), (o) => o.textContent)).toEqual([
      'CARD · 32 GB',
      'OTHER · 32 GB',
    ])
    expect(document.body.textContent).not.toMatch(/remove it/)
  })

  it('labels and chooses the one camera card among several cards', async () => {
    server([CARD, { ...OTHER, camera: true }])
    render(<App />)
    const select = await screen.findByRole('combobox', { name: 'Card' })
    await waitFor(() => {
      expect(select).toHaveValue(OTHER.path)
    })
    expect(screen.getByRole('option', { name: 'Camera card: OTHER · 32 GB' })).toBeInTheDocument()
  })

  it('chooses none when several cards look like camera cards', async () => {
    server([
      { ...CARD, camera: true },
      { ...OTHER, camera: true },
    ])
    render(<App />)
    const select = await screen.findByRole('combobox', { name: 'Card' })
    expect(select).toHaveValue('')
    expect(screen.getByRole('option', { name: 'Camera card: CARD · 32 GB' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Camera card: OTHER · 32 GB' })).toBeInTheDocument()
  })

  it('asks for a card when none is plugged in', async () => {
    server([])
    render(<App />)
    expect(await screen.findByText(/Insert the camera's SD card./)).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
    })
  })

  it('writes the default films when the customized films are left as they are', async () => {
    const made = server()
    const user = userEvent.setup()
    render(<App />)
    await next(user)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'edit this list' }))
    expect(screen.getByText('12 film simulations · 0 Olympus art filters')).toBeInTheDocument()
    expect(
      screen.getByText(/^Add puts a film simulation into ART 1, in place of .+\. Select another row of the menu/),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Write to SD card' }))
    await waitFor(() => {
      expect(made).toEqual([{ firmware: 'epm2mod', choices: DEFAULT, card: CARD.path, no_stabilizer: false }])
    })
  })

  it('puts a film simulation in place of the selected row when the menu is full', async () => {
    server()
    const user = userEvent.setup()
    render(<App />)
    await next(user)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'edit this list' }))
    await user.click(screen.getByRole('button', { name: /^Move ART 3, / }))
    expect(screen.getByText(/^Add puts a film simulation into ART 3, in place of /)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add Fujifilm C200 to ART 3' }))
    expect(screen.getByRole('button', { name: 'Move ART 3, Fujifilm C200' })).toBeInTheDocument()
    expect(screen.getByText('12 film simulations · 0 Olympus art filters')).toBeInTheDocument()
  })

  it('keeps Olympus art filters, and puts all 12 back', async () => {
    const made = server()
    const user = userEvent.setup()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    render(<App />)
    await next(user)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'edit this list' }))
    await user.click(screen.getByRole('button', { name: 'Remove Kodak Kodachrome 64 from ART 6' }))
    const row = screen.getByRole('button', { name: 'Move ART 6, Pin Hole' }).closest('li')
    expect(row).toHaveTextContent('Pin HoleOlympus art filter')
    expect(row?.querySelector('button[title]')).toBeNull() // no ×: nothing to remove
    expect(screen.getByText('Add puts a film simulation into ART 6, in place of Pin Hole.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Olympus art filters' }))
    expect(screen.getByText('0 film simulations · 12 Olympus art filters')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Olympus art filters' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Default film simulations' }))
    expect(screen.getByText('12 film simulations · 0 Olympus art filters')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Olympus art filters' }))
    await user.click(screen.getByRole('button', { name: 'Write to SD card' }))
    await waitFor(() => {
      expect(made).toHaveLength(1)
    })
    const [first] = made as { choices: string[] }[]
    expect(first?.choices).toEqual(Array.from({ length: 12 }, (_, index) => `ART${String(index + 1)}=olympus`))
    const menu = await screen.findByRole('region', { name: 'The ART menu after Load Looks' })
    expect(menu).toHaveTextContent('ART 6Pin Hole · Olympus art filter')
  })

  it('customizes the films and gives a zip', async () => {
    const made = server([])
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('radio', { name: /Download a zip/ }))
    await next(user)
    await next(user)
    await user.click(screen.getByRole('button', { name: 'edit this list' }))
    await user.click(screen.getByRole('button', { name: 'Remove Kodak Gold 200 from ART 2' }))
    expect(screen.getByText('11 film simulations · 1 Olympus art filter')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Add Fujifilm C200 to ART/ }))
    await user.click(screen.getByRole('button', { name: 'Create zip' }))
    await waitFor(() => {
      expect(made).toHaveLength(1)
    })
    const [first] = made as { choices: string[]; card: null }[]
    expect(first?.card).toBeNull()
    expect(first?.choices.slice(0, 3)).toEqual(['ART1=portra-400', 'ART2=c200', 'ART3=superia-400'])
    expect(await screen.findByRole('button', { name: 'Download EPM2Mod-card.zip' })).toBeInTheDocument()
    const steps = await screen.findByRole('list', { name: 'Install steps' })
    expect(steps).toHaveTextContent('Copy DCOLYMP and EPM2LOOK.BIN to the top of the SD card.')
    expect(steps).toHaveTextContent('MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK.')
  })
})

/** The Mac app: the webcam can be set up here; a firmware job can hang. */
function macServer(options: { writing?: boolean; writingAtLoad?: boolean } = {}) {
  server()
  const inner = fetch as unknown as (path: string, init?: RequestInit) => Promise<Response>
  const reply = (value: unknown) => Promise.resolve(new Response(JSON.stringify(value), { status: 200 }))
  const writing = {
    ...({} as Job),
    job: 1,
    firmware: 'original',
    step: 1,
    steps: 2,
    done: false,
    error: null,
    card: CARD.path,
  }
  vi.stubGlobal(
    'fetch',
    vi.fn((path: string, init?: RequestInit) => {
      if (path === '/api/webcam') return reply({ status: 'idle', error: '' })
      if (path === '/api/camera-device') return reply({ status: 'off', error: '', macos: 15, menubar: 'off' })
      if (path === '/api/tether') return reply({ status: 'idle', folder: '', only: 'both', label: null })
      if (path === '/api/ping') return reply({ ok: true })
      // writing: the job made here writes on; writingAtLoad: a job already writes when the page opens (another tab)
      if (options.writing && path === '/api/make') {
        options.writingAtLoad = true
        return reply(writing)
      }
      if (options.writingAtLoad && path === '/api/job') return reply(writing)
      return inner(path, init)
    }),
  )
}

const menuItems = () => screen.getAllByRole('menuitemradio')

describe('the menu (docs/dev/local-app.md)', () => {
  it('goes between the tools, keeps the installer step, and starts over (K1 to K4, K6)', async () => {
    macServer()
    const user = userEvent.setup()
    render(<App />)
    expect(await screen.findByRole('heading', { name: 'What do you want to do?' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Menu' })).toBeNull()
    expect(within(screen.getByRole('main')).getAllByRole('button')).toHaveLength(3)
    await user.click(screen.getByRole('button', { name: /^Install or update firmware/ }))
    await next(user)
    expect(screen.getByRole('heading', { name: 'Choose what to install' })).toBeInTheDocument()

    const menu = screen.getByRole('button', { name: 'Menu' })
    expect(menu).toHaveAttribute('aria-haspopup', 'menu')
    expect(screen.getByRole('banner').querySelector('button')).toBe(menu)
    await user.click(menu)
    expect(menuItems().map((item) => [item.textContent, item.getAttribute('aria-checked')])).toEqual([
      ['Install or update firmware', 'true'],
      ['Film simulations', 'false'],
      ['Set up webcam and tethering', 'false'],
    ])
    expect(screen.getByRole('menuitem', { name: 'Help' })).toHaveAttribute(
      'href',
      expect.stringContaining('docs/user/install.md') as string,
    )
    await user.click(screen.getByRole('menuitemradio', { name: 'Set up webcam and tethering' }))
    expect(screen.queryByRole('menu')).toBeNull()
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Set up webcam and tethering' })).toHaveFocus()
    })
    expect(document.title).toBe('EPM2Mod Set up webcam and tethering')
    expect(screen.getByRole('banner')).toHaveTextContent('Set up webcam and tethering')

    await user.click(screen.getByRole('button', { name: 'Menu' }))
    expect(screen.getByRole('menuitem', { name: 'Help' })).toHaveAttribute(
      'href',
      expect.stringContaining('docs/guide/webcam.md') as string,
    )
    await user.click(screen.getByRole('menuitemradio', { name: 'Install or update firmware' }))
    expect(screen.getByRole('heading', { name: 'Choose what to install' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Menu' }))
    await user.click(screen.getByRole('menuitem', { name: 'Home' }))
    expect(screen.getByRole('heading', { name: 'What do you want to do?' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^Install or update firmware/ }))
    expect(screen.getByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
  })

  it('moves with the arrow keys and closes with Escape (K2)', async () => {
    macServer()
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: /^Set up webcam and tethering/ }))
    await user.click(screen.getByRole('button', { name: 'Menu' }))
    expect(screen.getByRole('menuitemradio', { name: 'Set up webcam and tethering' })).toHaveFocus()
    await user.keyboard('{ArrowDown}')
    expect(screen.getByRole('menuitem', { name: 'Help' })).toHaveFocus()
    await user.keyboard('{ArrowUp}{ArrowUp}{ArrowUp}')
    expect(screen.getByRole('menuitemradio', { name: 'Install or update firmware' })).toHaveFocus()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).toBeNull()
    expect(screen.getByRole('button', { name: 'Menu' })).toHaveFocus()
  })

  it('keeps the user in the firmware tool while it writes (K5)', async () => {
    macServer({ writing: true })
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: /^Install or update firmware/ }))
    await next(user)
    await user.click(screen.getByRole('radio', { name: /Olympus original/ }))
    await next(user)
    await user.click(screen.getByRole('button', { name: 'Menu' }))
    const menu = screen.getByRole('menu')
    expect(menu).toHaveTextContent('Writing, please wait')
    expect(screen.getByRole('menuitemradio', { name: 'Set up webcam and tethering' })).toHaveAttribute(
      'aria-disabled',
      'true',
    )
    expect(screen.getByRole('menuitem', { name: 'Home' })).toHaveAttribute('aria-disabled', 'true')
    await user.click(screen.getByRole('menuitemradio', { name: 'Set up webcam and tethering' }))
    await user.click(screen.getByRole('menuitem', { name: 'Home' }))
    expect(screen.queryByRole('heading', { name: 'Set up webcam and tethering' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'What do you want to do?' })).toBeNull()
  })

  it('a page opened while a job writes shows that job, locked (state-machine review F7)', async () => {
    macServer({ writingAtLoad: true })
    const user = userEvent.setup()
    render(<App />)
    expect(await screen.findByText('Writing, please wait')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Menu' }))
    expect(screen.getByRole('menuitemradio', { name: 'Set up webcam and tethering' })).toHaveAttribute(
      'aria-disabled',
      'true',
    )
  })

  it('Film simulations: choose, write to the card, then the Load Looks steps (review section 8, L1, L2, L4)', async () => {
    macServer()
    const made = (fetch as unknown as { mock: { calls: [string, RequestInit?][] } }).mock
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: /^Film simulations/ }))
    expect(await screen.findByRole('heading', { name: 'Choose the film simulations' })).toBeInTheDocument()
    expect(screen.getByText(/Install EPM2Mod firmware on your camera to load these/)).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByRole('heading', { name: 'Where to put the files' })).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Write to SD card' })).toBeEnabled()
    })
    await user.click(screen.getByRole('button', { name: 'Write to SD card' }))
    expect(await screen.findByRole('heading', { name: 'Load on the camera' })).toBeInTheDocument()
    expect(screen.getByText(/Load Looks → Load → OK/)).toBeVisible()
    const body = made.calls.find(([path]) => path === '/api/make')?.[1]?.body as string
    expect(JSON.parse(body)).toMatchObject({ firmware: 'films', card: CARD.path, choices: DEFAULT })
    await user.click(screen.getByRole('button', { name: 'Done' }))
    expect(await screen.findByRole('heading', { name: 'What do you want to do?' })).toBeInTheDocument()
  })
})
