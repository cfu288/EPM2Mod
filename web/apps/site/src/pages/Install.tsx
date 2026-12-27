import { useState, type KeyboardEvent, type ReactNode } from 'react'
import { ArrowDownTrayIcon } from '@heroicons/react/20/solid'
import { FIND_MENU, FlashDrawing, FlashSteps, LOAD_LOOKS_PATH, PRESET, REPO } from '@epm2mod/ui'

const DOWNLOAD = `${REPO}/releases/latest`
const UV = 'https://docs.astral.sh/uv/getting-started/installation/'
const GIT = 'https://git-scm.com/downloads'

type Way = 'installer' | 'cli'
const WAYS: { id: Way; label: string }[] = [
  { id: 'installer', label: 'Installer' },
  { id: 'cli', label: 'Command line' },
]

const INSTALL_CMD = `uv run epm2mod install --card /path/to/card ${PRESET.map((id, i) => `--film ART${String(i + 1)}=${id}`).join(' ')}`

function LoadLooks({ n }: { n: number }) {
  return (
    <Step n={n} title="Load the film simulations">
      <p>
        The card also holds a look pack: the film simulations you chose for the 12 ART entries. Load it:{' '}
        {LOAD_LOOKS_PATH}.
      </p>
    </Step>
  )
}

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="border-rule grid gap-4 border-t py-8 sm:grid-cols-[4rem_1fr]">
      <span className="font-display text-muted text-3xl font-extrabold">{n}</span>
      <div className="min-w-0">
        <h2 className="text-xl font-bold">{title}</h2>
        <div className="text-ink-soft mt-3 space-y-2">{children}</div>
      </div>
    </li>
  )
}

function Code({ children }: { children: string }) {
  return <pre className="bg-neutral-100 p-3 text-sm break-all whitespace-pre-wrap">{children}</pre>
}

/** The flash step. `date` names the date that the Firmware screen shows after this way of installing. */
function Flash({ n, date }: { n: number; date: string }) {
  return (
    <Step n={n} title="Update the camera">
      <FlashSteps />
      <p>
        {FIND_MENU.text} Go to MENU → SETUP → wrench tab → Firmware and check that it reads Body : 1.6 EPM2Mod and{' '}
        {date}.
      </p>
      <div className="max-w-xs">
        <FlashDrawing step={FIND_MENU} />
      </div>
    </Step>
  )
}

function CustomMenu({ n }: { n: number }) {
  return (
    <Step n={n} title="Show the Custom Menu">
      <p>
        Most features are in the Custom Menu (gears tab). If it is missing: MENU → SETUP → wrench tab → Menu Display →
        Custom Menu → On.
      </p>
    </Step>
  )
}

function InstallerSteps() {
  return (
    <ol>
      <Step n={1} title="Download">
        <p>Download the .dmg for macOS or the zip archive for Windows and Linux.</p>
        <a href={DOWNLOAD} className="btn bg-ink hover:text-ink mt-2 py-3 text-white hover:bg-white">
          Download from GitHub
          <ArrowDownTrayIcon aria-hidden="true" className="size-5" />
        </a>
      </Step>
      <Step n={2} title="Start">
        <dl className="grid grid-cols-[6rem_1fr] gap-y-2">
          <dt className="font-bold">macOS</dt>
          <dd>
            Open the .dmg and drag EPM2Mod to Applications. Eject the .dmg, then open EPM2Mod from Applications. When
            macOS prompts you, select Open.
          </dd>
          <dt className="font-bold">Windows</dt>
          <dd>
            Unzip the archive and double-click <code>Start (Windows).bat</code>. If Windows SmartScreen warns you,
            select More info → Run anyway.
          </dd>
          <dt className="font-bold">Linux</dt>
          <dd>
            Unzip the archive and run <code>./start.sh</code>.
          </dd>
        </dl>
      </Step>
      <Step n={3} title="Write the SD card">
        <p>
          Use an SD card you have already used in this camera so it has the folder the installer needs. Follow the page
          that opened in your browser to write the firmware to the card.
        </p>
      </Step>
      <Flash n={4} date="the release date" />
      <CustomMenu n={5} />
      <LoadLooks n={6} />
    </ol>
  )
}

function CliSteps() {
  return (
    <ol>
      <Step n={1} title="Get the code">
        <p>
          Install{' '}
          <a href={UV} className="underline">
            uv
          </a>{' '}
          and{' '}
          <a href={GIT} className="underline">
            git
          </a>
          , then:
        </p>
        <Code>{`git clone ${REPO}.git\ncd EPM2Mod`}</Code>
      </Step>
      <Step n={2} title="Write the card">
        <p>Put an SD card you have already used in this camera into your computer, then run this command:</p>
        <Code>{INSTALL_CMD}</Code>
        <p>
          <code>/path/to/card</code> is the card&apos;s folder: <code>uv run epm2mod cards</code> lists it. To use other
          film simulations, change the names: <code>uv run epm2mod films</code> lists them.
        </p>
      </Step>
      <Flash n={3} date="the date that install prints" />
      <CustomMenu n={4} />
      <LoadLooks n={5} />
    </ol>
  )
}

export function Install() {
  const [way, setWay] = useState<Way>(() => (window.location.hash === '#command-line' ? 'cli' : 'installer'))
  const choose = (next: Way) => {
    setWay(next)
    window.history.replaceState(null, '', next === 'cli' ? '#command-line' : window.location.pathname)
  }
  const onKey = (event: KeyboardEvent) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    const next = way === 'installer' ? 'cli' : 'installer'
    choose(next)
    document.getElementById(`tab-${next}`)?.focus()
  }

  return (
    <div className="mx-auto grid max-w-4xl gap-12 px-4 py-12 sm:px-6 lg:px-8 lg:py-16">
      <div className="min-w-0">
        <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">Install</h1>

        <div role="tablist" aria-label="How to install" className="mt-8 flex gap-1">
          {WAYS.map((w) => (
            <button
              key={w.id}
              id={`tab-${w.id}`}
              type="button"
              role="tab"
              aria-selected={way === w.id}
              aria-controls="install-steps"
              tabIndex={way === w.id ? 0 : -1}
              onKeyDown={onKey}
              onClick={() => {
                choose(w.id)
              }}
              className="btn aria-selected:bg-ink aria-selected:text-white"
            >
              {w.label}
            </button>
          ))}
        </div>

        <div id="install-steps" role="tabpanel" aria-labelledby={`tab-${way}`} className="mt-6">
          {way === 'installer' ? <InstallerSteps /> : <CliSteps />}
        </div>
      </div>

      <section className="min-w-0">
        <h2 className="section-title border-t-[6px] pt-4 text-lg">Change the film simulations</h2>
        {way === 'installer' ? (
          <p className="text-ink-soft mt-3">
            Create a new look pack on the Film Simulations page, or start the installer again and select Film
            simulations only. Load the new look pack with Load Looks without flashing the firmware again.
          </p>
        ) : (
          <div className="text-ink-soft mt-3 max-w-2xl space-y-2">
            <Code>{'uv run epm2mod films set --card /path/to/card --film ART2=velvia'}</Code>
            <p>
              This writes a new look pack. List every ART entry you want to keep; any entry you leave out returns to its
              Olympus art filter. Load the look pack with Load Looks without flashing the firmware again.
            </p>
          </div>
        )}
      </section>

      <section className="min-w-0">
        <h2 className="section-title border-t-[6px] pt-4 text-lg">Remove EPM2Mod</h2>
        {way === 'installer' ? (
          <p className="text-ink-soft mt-3">
            Start the installer again and select Olympus original as the firmware. Flash it the same way.
          </p>
        ) : (
          <div className="text-ink-soft mt-3 max-w-2xl space-y-2">
            <Code>{'uv run epm2mod restore --card /path/to/card'}</Code>
            <p>
              Then follow the steps that <code>restore</code> prints.
            </p>
          </div>
        )}
      </section>
    </div>
  )
}
