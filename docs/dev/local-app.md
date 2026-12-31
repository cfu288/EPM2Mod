# The local app's screens and state

The local app (`web/apps/local/`) is the web page people use on their computer to install EPM2Mod firmware, change film simulations, and use the camera as a webcam or for tethered shooting. Both `epm2mod serve` (which starts the local web server and opens the page) and the Mac app open it.

Events happen outside the page while you use it: a camera plugs in, a write continues across a page reload, or the server stops. The app keeps its screen state in reducers (functions that take the current state and an event and return the next state), and each page only renders that state. Keeping every move between screens in one tested place lets you go back or forward several steps in the installer without redoing any of them.

For example, if you reload the page while the server writes a look pack (the file with the film simulations), the mode reducer checks the active job and opens the Film simulations tool instead of the start screen.

See [web/README.md](../../web/README.md) to run and build the web apps, and see the user guides for how people use each tool.

## Modes

The app shows one tool at a time, and the mode reducer in `mode.ts` tracks which screen is active. Use this table when you need to see which condition puts the app into each mode.

| Mode | When |
|---|---|
| `loading` | The app has not yet asked the server what this computer can do. |
| `chooser` | The first screen. It shows one card for each tool that this computer offers. |
| `firmware` | The firmware installer. With no webcam on this computer, the app opens it at once and has no chooser. |
| `looks` | The Film simulations tool. It writes only the look pack. |
| `webcam` | The webcam setup (the Mac app only). |
| `tether` | Tethered shooting, while the connected camera has it or a run goes. |
| `gone` | The server stopped answering two pings in a row. Every screen gives way to one that says so. |

When the page opens while the server is already writing, it jumps straight to the tool showing that job. A look pack job opens the Film simulations tool, and any other job opens the installer.

The header menu lists the tools, Help, and Home. When the computer has a chooser (the first screen with one card per tool), Home returns to it, though the menu cannot leave the tool while a job writes.

## One reducer for each tool

Each tool separates its screen state from React rendering and server data so the UI stays consistent with ongoing jobs.

Each tool keeps its screen state in its own reducer:

- `flow.ts` for the installer
- `looksFlow.ts` for Film simulations
- `setupFlow.ts` for webcam
- `tetherFlow.ts` for tethered shooting

`App.tsx` only renders the current state, sends actions to the reducers, and makes the server calls. It stores server data that the screens display, such as the build description (the list of patches for a firmware image), the webcam device, and the camera's build label, in React state rather than in the reducers.

The camera's firmware version has a reducer of its own, `packages/ui/src/lib/firmware.ts`, which the website uses too. It keeps the version that a look pack is made for. A new reading from the camera replaces the user's choice, and a later choice replaces the reading. If there is neither, the page selects the version of the update file on the card, or else the newest one. A camera that does not give its version gets the oldest release, because every release reads that look pack.

Before starting a job, a button press asks its reducer first using `canMake` or `canStartWrite`. That check ensures a second press cannot start a second job.

## Tests

Table tests verify that every reducer handles every state and external event without missing a case. Five reducers have table tests:

- `mode.table.test.ts`
- `flow.table.test.ts`
- `looksFlow.test.ts`
- `setupFlow.table.test.ts`
- `packages/ui/src/lib/firmware.test.ts`

Each table lists every state and every event, including a reload, a card taken out, and a failed job. If you add a new state or event, the test fails until you add its row.
