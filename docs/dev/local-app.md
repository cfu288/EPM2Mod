# The local app's screens and state

This page explains how the local app (`web/apps/local/`) decides which screen to show. The app is the page that `epm2mod serve` and the Mac app open.

## Modes

The app shows one tool at a time. The mode reducer in `mode.ts` holds which one:

| Mode | When |
|---|---|
| `loading` | The app has not yet asked the server what this computer can do. |
| `chooser` | The first screen. It shows one card for each tool that this computer offers. |
| `firmware` | The firmware installer. With no webcam on this computer, the app opens it at once and has no chooser. |
| `looks` | The Film simulations tool. It writes only the look pack. |
| `webcam` | The webcam setup (the Mac app only). |
| `tether` | Tethered shooting, while the connected camera has it or a run goes. |
| `gone` | The server stopped answering two pings in a row. Every screen gives way to one that says so. |

A page that opens while the server writes opens the tool that shows the job. A look pack alone opens the Film simulations tool, and any other job opens the installer.

The header menu lists the tools, Help and Home. Where there is a chooser, Home goes back to it. While a job writes, the menu cannot leave the tool.

## One reducer for each tool

Each tool keeps its screen state in its own reducer: `flow.ts` (installer), `looksFlow.ts` (Film simulations), `setupFlow.ts` (webcam) and `tetherFlow.ts` (tethered shooting). `App.tsx` only renders the state and sends actions. It also makes the server calls.

Server data that the screens show is not screen state. Examples are the build description, the webcam device and the camera's build label. `App.tsx` keeps them as React state.

A press that starts a job asks its reducer first (`canMake`, `canStartWrite`). A second press then does not start a second job.

## Tests

Four reducers have a table test: `mode.table.test.ts`, `flow.table.test.ts`, `looksFlow.test.ts` and `setupFlow.table.test.ts`. A table lists every state and every event. The events include a reload, a card taken out and a failed job. A new state or event fails the test until its row is added.
