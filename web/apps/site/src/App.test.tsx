import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import docs from 'virtual:docs'
import App from './App'
import { features } from './features'

const nav = () => screen.getByRole('navigation', { name: 'Main' })
const carousel = () => screen.getByRole('region', { name: 'Film simulation comparison' })
const pressed = (group: string) =>
  within(within(carousel()).getByRole('group', { name: group })).getByRole('button', { pressed: true })

beforeEach(() => {
  window.history.replaceState(null, '', import.meta.env.BASE_URL)
  window.scrollTo = () => undefined
})

describe('App', () => {
  it('starts on the home page with all fifteen camera features', () => {
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('EPM2Mod')
    expect(within(screen.getByRole('region', { name: 'Features' })).getAllByRole('listitem')).toHaveLength(15)
    expect(within(nav()).getByRole('link', { name: /GitHub/ })).toHaveAttribute(
      'href',
      'https://github.com/cfu288/EPM2Mod',
    )
  })

  it('goes to each page from the menu', async () => {
    const user = userEvent.setup()
    render(<App />)
    for (const [name, path] of [
      ['Features', 'features'],
      ['Film Simulations', 'films'],
      ['Install', 'install'],
      ['Docs', 'docs'],
    ] as const) {
      await user.click(within(nav()).getByRole('link', { name }))
      expect(await screen.findByRole('heading', { level: 1, name })).toBeVisible()
      expect(within(nav()).getByRole('link', { name })).toHaveAttribute('aria-current', 'page')
      expect(window.location.pathname).toBe(`${import.meta.env.BASE_URL}${path}`)
    }
  })
})

describe('Features', () => {
  it('names the release that first had each feature, and says when no release has it', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(within(nav()).getByRole('link', { name: 'Features' }))
    const version = (name: string) => screen.getByRole('region', { name })
    expect(version('Level gauge')).toHaveTextContent('EPM2Mod 2026.11.30 or newer')
    expect(version('Snap focus')).toHaveTextContent('EPM2Mod 2026.12.11 or newer')
    expect(version('Mysets on Fn and the top menu')).toHaveTextContent(
      /EPM2Mod 2026\.12\.11 or newer\. Myset Cycle: (Coming in|EPM2Mod 20(?!26))/,
    )
    expect(version('Webcam')).toHaveTextContent('EPM2Mod 2026.12.29 or newer')
    for (const { name } of features) expect(version(name)).toHaveTextContent(/or newer|Coming in the next release/)
  })
})

describe('Films', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', `${import.meta.env.BASE_URL}films`)
  })

  it('changes the film with left and right, the scene with up and down', async () => {
    const user = userEvent.setup()
    render(<App />)
    expect(pressed('Film simulation')).toHaveTextContent('Portra 400')
    expect(pressed('Scene')).toHaveAccessibleName('Scene 1')

    pressed('Film simulation').focus()
    await user.keyboard('{ArrowRight}')
    expect(pressed('Film simulation')).toHaveTextContent('Gold 200')
    await user.keyboard('{ArrowLeft}{ArrowLeft}')
    expect(pressed('Film simulation')).toHaveTextContent('Natural')
    await user.keyboard('{ArrowDown}')
    expect(pressed('Scene')).toHaveAccessibleName('Scene 2')
    await user.keyboard('{ArrowUp}{ArrowUp}')
    expect(pressed('Scene')).toHaveAccessibleName('Scene 9')
  })

  it('likes a film simulation, marks its button and keeps it after a reload', async () => {
    const user = userEvent.setup()
    localStorage.clear()
    const { unmount } = render(<App />)
    const filmButton = () =>
      within(within(carousel()).getByRole('group', { name: 'Film simulation' })).getByRole('button', {
        name: /Portra 400/,
      })
    expect(filmButton()).not.toHaveTextContent('liked')
    await user.click(within(carousel()).getByRole('button', { name: 'Like Portra 400' }))
    expect(within(carousel()).getByRole('button', { name: 'Like Portra 400' })).toHaveAttribute('aria-pressed', 'true')
    expect(filmButton()).toHaveTextContent('liked')

    await user.keyboard('l')
    expect(filmButton()).not.toHaveTextContent('liked')
    await user.keyboard('l')
    expect(filmButton()).toHaveTextContent('liked')

    unmount()
    render(<App />)
    expect(filmButton()).toHaveTextContent('liked')
    await user.click(within(carousel()).getByRole('button', { name: 'Like Portra 400' }))
    expect(filmButton()).not.toHaveTextContent('liked')
    localStorage.clear()
  })

  it('puts a liked film simulation first in the look pack and downloads it', async () => {
    const user = userEvent.setup()
    localStorage.clear()
    const saved: Blob[] = []
    URL.createObjectURL = (blob: Blob) => {
      saved.push(blob)
      return 'blob:pack'
    }
    URL.revokeObjectURL = () => undefined
    render(<App />)
    const pack = () => screen.getByRole('region', { name: 'Create a look pack' })
    expect(within(pack()).queryByRole('button', { name: /^Move ART/ })).toBeNull()
    await user.click(within(pack()).getByRole('button', { name: 'Choose film simulations' }))
    expect(await within(pack()).findByRole('button', { name: /^Move ART 1,/ })).toHaveAccessibleName(
      'Move ART 1, Kodak Portra 400',
    )

    await user.click(within(carousel()).getByRole('button', { name: 'Ektar 100' }))
    await user.click(within(carousel()).getByRole('button', { name: 'Like Ektar 100' }))
    expect(await within(pack()).findByRole('button', { name: /^Move ART 1,/ })).toHaveAccessibleName(
      'Move ART 1, Kodak Ektar 100',
    )
    expect(within(pack()).getAllByText(', liked')).toHaveLength(1)

    await user.click(within(pack()).getByRole('button', { name: 'Download EPM2LOOK.BIN' }))
    expect(saved).toHaveLength(1)
    localStorage.clear()
  })

  it('shows the installer first and the command line on a click', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', `${import.meta.env.BASE_URL}install`)
    render(<App />)
    expect(screen.getByRole('tab', { name: 'Installer' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.queryByText(/git clone/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Command line' }))
    expect(screen.getByText(/git clone/)).toBeInTheDocument()
    expect(screen.getByText(/epm2mod restore/)).toBeInTheDocument()
    expect(window.location.hash).toBe('#command-line')
  })

  it('lists all 48 film simulations in the look pack: 12 in the ART menu, the rest to add', async () => {
    render(<App />)
    const pack = screen.getByRole('region', { name: 'Create a look pack' })
    await userEvent.click(within(pack).getByRole('button', { name: 'Choose film simulations' }))
    expect(await within(pack).findAllByRole('button', { name: /^Move ART/ })).toHaveLength(12)
    expect(within(pack).getAllByRole('button', { name: /^Add / })).toHaveLength(36)
  })

  it('shows the license of each film simulation with its own terms', async () => {
    render(<App />)
    const pack = screen.getByRole('region', { name: 'Create a look pack' })
    await userEvent.click(within(pack).getByRole('button', { name: 'Choose film simulations' }))
    expect(await within(pack).findAllByText('From Fujifilm Camera Profiles by abpy · CC BY-NC-SA 4.0')).toHaveLength(3)
    expect(within(pack).getAllByText('From RawTherapee Film Simulation Collection · CC BY-SA 4.0')).toHaveLength(12)
    expect(screen.getByText(/are for non-commercial use only/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'RawTherapee Film Simulation Collection' })).toBeInTheDocument()
  })

  it('lists the docs and opens a guide from the list, with its pictures and links', async () => {
    const user = userEvent.setup()
    window.history.replaceState(null, '', `${import.meta.env.BASE_URL}docs`)
    render(<App />)
    const guides = await screen.findByRole('region', { name: 'User guides' })
    expect(
      within(screen.getByRole('region', { name: 'Developer' })).getByRole('link', {
        name: 'Feasibility and real limits',
      }),
    ).toBeVisible()
    // When a guide changes, keep this test passing: open any user guide with a picture
    const pages = await Promise.all(docs.map(async (doc) => ({ doc, html: (await doc.load()).default })))
    const picture = (html: string) => new DOMParser().parseFromString(html, 'text/html').querySelector('img[alt]')
    const found = pages.find(({ doc, html }) => doc.section === 'user' && picture(html))
    if (!found) throw new Error('no user guide has a picture')
    const { doc, html } = found
    const page = new DOMParser().parseFromString(html, 'text/html')
    const src = page.querySelector('img[alt]')?.getAttribute('src') ?? ''
    const alt = page.querySelector('img[alt]')?.getAttribute('alt') ?? ''
    const link = page.querySelector('a[href]:not([href^="#"])')
    // a guide suspends the page while it loads, which React's tests must await
    await act(async () => user.click(within(guides).getByRole('link', { name: doc.title })))
    expect(await screen.findByRole('heading', { level: 1, name: doc.title })).toBeVisible()
    expect(window.location.pathname).toBe(`${import.meta.env.BASE_URL}docs/${doc.path}`)
    expect(screen.getAllByRole('img', { name: alt })[0]).toHaveAttribute('src', src)
    expect(src).not.toMatch(/__DOCIMG_/)
    if (link)
      expect(screen.getAllByRole('link', { name: link.textContent })[0]).toHaveAttribute(
        'href',
        link.getAttribute('href'),
      )
  })

  it('opens a guide even when its anchor has a malformed escape', async () => {
    window.history.replaceState(null, '', `${import.meta.env.BASE_URL}docs/guide/webcam#%`)
    // eslint-disable-next-line @typescript-eslint/require-await -- the async act waits for the guide
    await act(async () => render(<App />))
    expect(await screen.findByRole('heading', { level: 1, name: 'Webcam' })).toBeVisible()
  })

  it('says when a docs address has no page', () => {
    window.history.replaceState(null, '', `${import.meta.env.BASE_URL}docs/guide/nothing`)
    render(<App />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Page not found')
  })
})
