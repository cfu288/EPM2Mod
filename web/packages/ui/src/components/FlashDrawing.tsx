import back from '../assets/manual/back.svg?raw'
import bottom from '../assets/manual/bottom.svg?raw'
import front from '../assets/manual/front.svg?raw'
import type { FlashStep } from '../lib/flashSteps'

// The camera drawings are the E-PM2 instruction manual's own (pages 8 and 9, cut by web/scripts/manual_figures.py);
// our layer on top marks what the step asks for. The style is inside the SVG so the same markup plays as a file in
// Markdown (flashSvgs.test.tsx). Without animation (prefers-reduced-motion) every state is drawn at rest with the
// same meaning: a held button is filled, a quick press has an arrow, a button to find is ringed in blue, the lamp
// is lit, a blinking lamp has rays, and the numbered labels give the order of the hold.
const STYLE = `
.fs-thin{fill:none;stroke:#000;stroke-width:1}
.fs-arrow{fill:none;stroke:#000;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}
.fs-key{fill:#000;fill-opacity:.85;stroke:#000;stroke-width:1.5}
.fs-tap{fill:none;stroke:#000;stroke-width:1.5}
.fs-find{fill:none;stroke:#2563eb;stroke-width:3}
.fs-label{font:600 18px Helvetica,Arial,sans-serif;fill:#000;paint-order:stroke;stroke:#fff;stroke-width:4px;stroke-linejoin:round}
.fs-lamp{fill:#ff8a00;stroke:#000;stroke-width:1}
.fs-glow{fill:#ff8a00;opacity:.4}
.fs-rays{stroke:#ff8a00;stroke-width:3.5;stroke-linecap:round}
@media (prefers-reduced-motion:no-preference){
.fs-tap{animation:fs-tap 1.6s infinite}
.fs-twice .fs-tap{animation:fs-tap2 2.4s infinite}
.fs-blink{animation:fs-blink 1s steps(1) infinite}
.fs-card{animation:fs-card 2.4s ease-in-out infinite}
.fs-s1{animation:fs-s1 7s infinite}
.fs-s2{animation:fs-s2 7s infinite}
.fs-s3{animation:fs-s3 7s infinite}
.fs-s4{animation:fs-s4 7s infinite}
}
@keyframes fs-tap{0%,40%,80%,100%{fill:none}45%,75%{fill:#000}}
@keyframes fs-tap2{0%,30%,50%,60%,80%,100%{fill:none}33%,47%,63%,77%{fill:#000}}
@keyframes fs-blink{50%{opacity:0}}
@keyframes fs-card{0%{transform:translateY(0);opacity:1}70%{transform:translateY(-22px);opacity:1}100%{transform:translateY(-22px);opacity:0}}
@keyframes fs-s1{0%,10%{opacity:0}12%,72%{opacity:1}74%,100%{opacity:0}}
@keyframes fs-s2{0%,30%{opacity:0}32%,72%{opacity:1}74%,100%{opacity:0}}
@keyframes fs-s3{0%,52%{opacity:0}54%,100%{opacity:1}}
@keyframes fs-s4{0%,72%{opacity:0}74%,100%{opacity:1}}
`

/** The inside of a figure's SVG file, and its viewBox. */
const art = (svg: string) => ({
  box: /viewBox="([^"]+)"/.exec(svg)?.[1] ?? '0 0 1 1',
  inner: svg.replace(/^<svg[^>]*>/, '').replace(/<\/svg>\s*$/, ''),
})
const BACK = art(back)
const FRONT = art(front)
const BOTTOM = art(bottom)

// Where the parts are in this drawing's 400 x 205 box: the back view at (0, 22) scaled 1.468 from the manual's
// points, the front view at (212, 38) scaled 1.139.
const ON_OFF = { x: 135, y: 57.5 }
const ON_OFF_FRONT = { x: 285.5, y: 62.8 }
const OK = { x: 165.9, y: 148.2 }
const MENU = { x: 157.8, y: 165.1 }
const LAMP = { x: 365.3, y: 95.4 }

/** Short rays around the lamp: the sign of a blinking lamp. */
const rays = ({ x, y }: { x: number; y: number }) =>
  [0, 60, 120, 180, 240, 300]
    .map((deg) => {
      const [c, s] = [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180)]
      const at = (r: number) => `${(x + r * c).toFixed(1)} ${(y + r * s).toFixed(1)}`
      return `M${at(8)}L${at(16)}`
    })
    .join('')

const Figure = ({
  fig,
  x,
  y,
  width,
  height,
}: {
  fig: typeof BACK
  x: number
  y: number
  width: number
  height: number
}) => (
  <svg
    aria-hidden="true"
    x={x}
    y={y}
    width={width}
    height={height}
    viewBox={fig.box}
    dangerouslySetInnerHTML={{ __html: fig.inner }}
  />
)

const Key = ({
  at,
  className,
  rx = 7,
  ry = 4,
}: {
  at: { x: number; y: number }
  className: string
  rx?: number
  ry?: number
}) => <ellipse className={className} cx={at.x} cy={at.y} rx={rx} ry={ry} />

const Lamp = ({ className = '' }: { className?: string }) => (
  <g className={className}>
    <circle className="fs-glow" cx={LAMP.x} cy={LAMP.y} r="10" />
    <circle className="fs-lamp" cx={LAMP.x} cy={LAMP.y} r="4" />
  </g>
)

/** The drawing of one flash step. */
export function FlashDrawing({ step }: { step: FlashStep }) {
  const { card, power, hold, lamp, handsOff, menu } = step.scene
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 205" role="img" aria-label={step.alt}>
      <title>{step.alt}</title>
      <style>{STYLE}</style>
      {card ? (
        <>
          <Figure fig={BOTTOM} x={40} y={4} width={320} height={196} />
          {/* the battery and card compartment cover */}
          <rect className="fs-find" x="174" y="127" width="84" height="53" rx="6" transform="rotate(-4 216 153)" />
          <g className="fs-card">
            <path fill="#fff" stroke="#000" strokeWidth="1.5" d="M300 160h16l6 6v18h-22z" />
          </g>
          <text className="fs-label" x="398" y="24" textAnchor="end">
            Battery and card
          </text>
          <path className="fs-thin" d="M340 30L262 132" />
        </>
      ) : (
        <>
          <Figure fig={BACK} x={0} y={22} width={210} height={161.5} />
          <Figure fig={FRONT} x={212} y={38} width={188} height={139} />
        </>
      )}
      {power && (
        <g className={power === 'twice' ? 'fs-twice' : ''}>
          <Key at={ON_OFF} className="fs-tap" />
          <Key at={ON_OFF_FRONT} className="fs-tap" />
          <path
            className="fs-arrow"
            d={
              power === 'twice'
                ? `M${String(ON_OFF.x - 8)} 30v18m-6-6l6 6l6-6M${String(ON_OFF.x + 8)} 30v18m-6-6l6 6l6-6`
                : `M${String(ON_OFF.x)} 30v18m-6-6l6 6l6-6`
            }
          />
          <text className="fs-label" x={ON_OFF.x} y="22" textAnchor="middle">
            {power === 'twice' ? 'ON/OFF: off, then on' : 'Press ON/OFF'}
          </text>
        </g>
      )}
      {hold && (
        <>
          <g className="fs-s1">
            <Key at={OK} className="fs-key" rx={6} ry={6} />
            <path className="fs-thin" d={`M${String(OK.x)} ${String(OK.y + 7)}V190`} />
            <text className="fs-label" x={OK.x} y="202" textAnchor="middle">
              1 Hold OK
            </text>
          </g>
          <g className="fs-s2">
            <Key at={ON_OFF} className="fs-key" />
            <Key at={ON_OFF_FRONT} className="fs-key" />
            <path className="fs-thin" d={`M${String(ON_OFF.x)} 28V52`} />
            <text className="fs-label" x={ON_OFF.x} y="22" textAnchor="middle">
              2 Hold ON/OFF too
            </text>
          </g>
          <g className="fs-s3">
            <Lamp />
            <path className="fs-thin" d={`M${String(LAMP.x)} 34V84`} />
            <text className="fs-label" x="398" y="28" textAnchor="end">
              3 Lamp lit
            </text>
          </g>
          <text className="fs-label fs-s4" x="398" y="202" textAnchor="end">
            4 Let go of both
          </text>
        </>
      )}
      {lamp && (
        <>
          <Lamp className={lamp === 'blink' ? 'fs-blink' : ''} />
          {lamp === 'blink' && <path className="fs-rays" d={rays(LAMP)} />}
          <path className="fs-thin" d={`M${String(LAMP.x)} 34V84`} />
          <text className="fs-label" x="398" y="28" textAnchor="end">
            {lamp === 'blink' ? 'Lamp blinks' : 'Lamp lit'}
          </text>
        </>
      )}
      {handsOff && (
        <text className="fs-label" x="200" y="202" textAnchor="middle">
          Hands off
        </text>
      )}
      {menu && (
        <>
          <Key at={MENU} className="fs-find" rx={7} ry={6} />
          <path className="fs-thin" d={`M${String(MENU.x)} ${String(MENU.y + 7)}V188`} />
          <text className="fs-label" x={MENU.x} y="202" textAnchor="middle">
            Find MENU
          </text>
        </>
      )}
    </svg>
  )
}
