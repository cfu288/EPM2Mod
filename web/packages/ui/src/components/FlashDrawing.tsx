import type { FlashStep } from '../lib/flashSteps'

// Our own outline of the E-PM2, back and front side by side; button and lamp places from the camera manual's
// "Names of parts". The style is inside the SVG so the same markup plays as a file in Markdown (flashSvgs.test.tsx).
// Without animation (prefers-reduced-motion) every state is drawn at rest with the same meaning: a held button is
// filled, a quick press has an arrow, the lamp is lit, a blinking lamp has rays, and the labels say the rest.
const STYLE = `
.fs-line{fill:none;stroke:#000;stroke-width:1.5;stroke-linejoin:round}
.fs-thin{fill:none;stroke:#000;stroke-width:1}
.fs-arrow{fill:none;stroke:#000;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}
.fs-key{fill:#fff;stroke:#000;stroke-width:1.5}
.fs-on .fs-key{fill:#000}
.fs-release .fs-key,.fs-twice .fs-key{fill:#fff}
.fs-point{stroke:#2563eb;stroke-width:3}
.fs-label{font:600 20px Helvetica,Arial,sans-serif;fill:#000}
.fs-view{font:20px Helvetica,Arial,sans-serif;fill:#333}
.fs-lamp{fill:#fff;stroke:#000;stroke-width:1}
.fs-lit .fs-lamp{fill:#ff8a00}
.fs-glow{fill:#ff8a00;opacity:0}
.fs-lit .fs-glow{opacity:.35}
.fs-rays{stroke:#ff8a00;stroke-width:3.5;stroke-linecap:round}
.fs-ring{fill:none;stroke:#000;stroke-width:1.5;opacity:0;transform-box:fill-box;transform-origin:center}
.fs-first{opacity:0}
@media (prefers-reduced-motion:no-preference){
.fs-hold .fs-ring{animation:fs-ring 1.6s ease-out infinite}
.fs-twice .fs-key{animation:fs-tap2 2.4s infinite}
.fs-release .fs-key{animation:fs-let 4s infinite}
.fs-lights .fs-lamp{animation:fs-on 4s infinite}
.fs-lights .fs-glow{animation:fs-glow-on 4s infinite}
.fs-blink .fs-lamp{animation:fs-blink 1s steps(1) infinite}
.fs-blink .fs-glow,.fs-blink .fs-rays{animation:fs-glow-blink 1s steps(1) infinite}
.fs-card{animation:fs-card 2.4s ease-in-out infinite}
.fs-first{animation:fs-first 4s infinite}
.fs-then{animation:fs-then 4s infinite}
}
@keyframes fs-first{0%,55%{opacity:1}57%,100%{opacity:0}}
@keyframes fs-then{0%,55%{opacity:0}57%,100%{opacity:1}}
@keyframes fs-ring{0%{opacity:.8;transform:scale(1)}100%{opacity:0;transform:scale(1.8)}}
@keyframes fs-tap2{0%,30%,50%,60%,80%,100%{fill:#fff}33%,47%,63%,77%{fill:#000}}
@keyframes fs-let{0%,57%{fill:#000}60%,100%{fill:#fff}}
@keyframes fs-on{0%,55%{fill:#fff}57%,100%{fill:#ff8a00}}
@keyframes fs-glow-on{0%,55%{opacity:0}57%,100%{opacity:.35}}
@keyframes fs-blink{50%{fill:#fff}}
@keyframes fs-glow-blink{50%{opacity:0}}
@keyframes fs-card{0%{transform:translateY(0);opacity:1}70%{transform:translateY(-22px);opacity:1}100%{transform:translateY(-22px);opacity:0}}
`

const POWER_LABEL = {
  point: 'Find ON/OFF',
  hold: 'Hold ON/OFF too',
  release: 'Let go of ON/OFF',
  twice: 'ON/OFF: off, then on',
} as const

/** Short rays around the lamp at (x, y): the sign of a blinking lamp. */
const rays = (x: number, y: number) =>
  [0, 60, 120, 180, 240, 300]
    .map((deg) => {
      const [c, s] = [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180)]
      const at = (r: number) => `${(x + r * c).toFixed(1)} ${(y + r * s).toFixed(1)}`
      return `M${at(9)}L${at(19)}`
    })
    .join('')

/** The drawing of one flash step. */
export function FlashDrawing({ step }: { step: FlashStep }) {
  const { card, ok, power, lamp, handsOff, menu } = step.scene
  const okOn = ok === undefined ? '' : `fs-on fs-${ok}`
  const powerOn = power === undefined || power === 'point' ? '' : `fs-on fs-${power}`
  const lampOn = lamp === undefined ? '' : `fs-lit fs-${lamp}`
  const then = (on: boolean) => (on ? 'fs-label fs-then' : 'fs-label')
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 205" role="img" aria-label={step.alt}>
      <title>{step.alt}</title>
      <style>{STYLE}</style>
      {/* the back: body, monitor, hot shoe, shutter button, the small buttons and the arrow pad */}
      <rect className="fs-line" x="10" y="40" width="232" height="128" rx="14" />
      <rect className="fs-thin" x="24" y="54" width="138" height="100" rx="3" />
      <path className="fs-line" d="M92 40v-9h44v9" />
      <rect className="fs-line" x="192" y="31" width="30" height="9" rx="3" />
      <circle className="fs-thin" cx="226" cy="64" r="5" />
      <circle className="fs-thin" cx="182" cy="88" r="4.5" />
      <circle className={menu ? 'fs-thin fs-point' : 'fs-thin'} cx="182" cy="146" r="4.5" />
      {menu && (
        <>
          <path className="fs-thin" d="M182 152v20" />
          <text className="fs-label" x="182" y="192" textAnchor="middle">
            Find MENU
          </text>
        </>
      )}
      <circle className="fs-line" cx="206" cy="117" r="22" />
      <g className={okOn}>
        <circle className="fs-ring" cx="206" cy="117" r="9" />
        <circle className="fs-key" cx="206" cy="117" r="9" />
      </g>
      <text className="fs-view" x="10" y="18">
        Back
      </text>
      {/* ON/OFF sits on top, nearer the middle than the shutter button */}
      <g className={powerOn}>
        <rect className="fs-ring" x="160" y="33" width="20" height="7" rx="2" />
        <rect
          className={power === 'point' ? 'fs-key fs-point' : 'fs-key'}
          x="160"
          y="33"
          width="20"
          height="7"
          rx="2"
        />
      </g>
      {handsOff && (
        <text className="fs-label" x="93" y="192" textAnchor="middle">
          Hands off
        </text>
      )}
      {power && (
        <>
          <path
            className={power === 'twice' ? 'fs-arrow' : 'fs-thin'}
            d={
              {
                point: 'M170 25v6',
                hold: 'M170 25v6',
                release: 'M170 25v6',
                twice: 'M156 22v10m-6-6l6 6l6-6M184 22v10m-6-6l6 6l6-6',
              }[power]
            }
          />
          {power === 'release' && (
            <text className="fs-label fs-first" x="170" y="15" textAnchor="middle">
              {POWER_LABEL.hold}
            </text>
          )}
          <text className={then(power === 'release')} x="170" y="15" textAnchor="middle">
            {POWER_LABEL[power]}
          </text>
        </>
      )}
      {ok && (
        <>
          <path className="fs-thin" d="M206 142v30" />
          {ok === 'release' && (
            <text className="fs-label fs-first" x="206" y="192" textAnchor="middle">
              Hold OK
            </text>
          )}
          <text className={then(ok === 'release')} x="206" y="192" textAnchor="middle">
            {ok === 'release' ? 'Let go of OK' : 'Hold OK'}
          </text>
        </>
      )}
      {card && (
        <>
          <g className="fs-card">
            <path className="fs-key" d="M60 172h16l6 6v18h-22z" />
          </g>
          <path className="fs-line" d="M96 196v-26m-5 5l5-5l5 5" />
          <text className="fs-label" x="106" y="190">
            Battery and card
          </text>
        </>
      )}
      {/* the front: body, grip, mount, the buttons on top and the lamp */}
      <rect className="fs-line" x="258" y="72" width="132" height="82" rx="10" />
      <path className="fs-thin" d="M272 76v74" />
      <circle className="fs-line" cx="328" cy="115" r="30" />
      <circle className="fs-thin" cx="328" cy="115" r="24" />
      <rect className="fs-line" x="276" y="64" width="20" height="8" rx="3" />
      <g className={powerOn}>
        <rect
          className={power === 'point' ? 'fs-key fs-point' : 'fs-key'}
          x="302"
          y="66"
          width="13"
          height="6"
          rx="2"
        />
      </g>
      <g className={lampOn}>
        <circle className="fs-glow" cx="372" cy="88" r="10" />
        {lamp === 'blink' && <path className="fs-rays" d={rays(372, 88)} />}
        <circle className="fs-lamp" cx="372" cy="88" r="5" />
      </g>
      {/* before it lights, the lamp is pointed at so the user knows where to look */}
      {!lamp && (
        <>
          <path className="fs-thin" d="M372 58v22" />
          <text className="fs-view" x="390" y="54" textAnchor="end">
            Lamp
          </text>
        </>
      )}
      {lamp && (
        <text className={then(lamp === 'lights')} x="390" y="54" textAnchor="end">
          {{ blink: 'Lamp blinks', lit: 'Lamp lit', lights: 'Lamp lit' }[lamp]}
        </text>
      )}
      <text className="fs-view" x="390" y="18" textAnchor="end">
        Front
      </text>
    </svg>
  )
}
