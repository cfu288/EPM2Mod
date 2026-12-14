// Bounded Levenberg–Marquardt with a forward-difference Jacobian and scipy's soft_l1 loss. It stands in for
// scipy.optimize.least_squares(..., bounds, loss="soft_l1", f_scale) that fit_lut.py uses (a different algorithm:
// the results agree to within what experiments/2026-12-01-lut-camera-test/scripts/compare_lut_fit.py reports, not bit for bit).

export interface LmOptions {
  lo: ArrayLike<number>
  hi: ArrayLike<number>
  /** The most residual evaluations, as least_squares' max_nfev (the Jacobian's are not counted). */
  maxNfev: number
  /** The robust loss's scale: one for every residual, or one per residual (Infinity: plain least squares). */
  fScale: number | Float64Array
  /**
   * Columns of the Jacobian that only need the last part of the residual function: when given, the Jacobian calls
   * `fun(x, out, cheap)` with `cheap` true for these columns, and the function may reuse work from its last full call.
   */
  cheapFrom?: number
  onIteration?: (nfev: number, cost: number) => void
}

export interface LmResult {
  x: Float64Array
  cost: number
  nfev: number
}

const EPS = Math.sqrt(2.220446049250313e-16)
// web/scripts/fit_lut_lm.py is this algorithm in Python, with the same arithmetic in the same order: keep them in step

function robust(raw: Float64Array, out: Float64Array, scale: number | Float64Array): number {
  // soft_l1: rho(z) = 2 (sqrt(1 + z) - 1), z = (r / fs)^2; out = sign(r) fs sqrt(rho), so 0.5 |out|^2 is scipy's cost
  let cost = 0
  for (let i = 0; i < raw.length; i++) {
    const r = raw[i] ?? 0
    const fs = typeof scale === 'number' ? scale : (scale[i] ?? 0)
    if (fs === Infinity) {
      out[i] = r
      cost += r * r
      continue
    }
    const q = r / fs
    const z = q * q
    const v = Math.sign(r) * fs * Math.sqrt(2 * (Math.sqrt(1 + z) - 1))
    out[i] = v
    cost += v * v
  }
  return cost / 2
}

/** Cholesky solve of the n × n system A x = b in place (A is overwritten); false if A is not positive definite. */
function solve(A: Float64Array, b: Float64Array, n: number): boolean {
  for (let j = 0; j < n; j++) {
    let d = A[j * n + j] ?? 0
    for (let k = 0; k < j; k++) d -= (A[j * n + k] ?? 0) * (A[j * n + k] ?? 0)
    if (!(d > 0)) return false
    d = Math.sqrt(d)
    A[j * n + j] = d
    for (let i = j + 1; i < n; i++) {
      let s = A[i * n + j] ?? 0
      for (let k = 0; k < j; k++) s -= (A[i * n + k] ?? 0) * (A[j * n + k] ?? 0)
      A[i * n + j] = s / d
    }
  }
  for (let i = 0; i < n; i++) {
    let s = b[i] ?? 0
    for (let k = 0; k < i; k++) s -= (A[i * n + k] ?? 0) * (b[k] ?? 0)
    b[i] = s / (A[i * n + i] ?? 1)
  }
  for (let i = n - 1; i >= 0; i--) {
    let s = b[i] ?? 0
    for (let k = i + 1; k < n; k++) s -= (A[k * n + i] ?? 0) * (b[k] ?? 0)
    b[i] = s / (A[i * n + i] ?? 1)
  }
  return true
}

/** Minimise 0.5 Σ rho(fun(x)²) within the bounds. `fun` writes `m` raw residuals to `out`. */
export function lm(
  fun: (x: Float64Array, out: Float64Array, cheap: boolean) => void,
  m: number,
  x0: ArrayLike<number>,
  o: LmOptions,
): LmResult {
  const n = x0.length
  const lo = Float64Array.from(o.lo)
  const hi = Float64Array.from(o.hi)
  const clip = (x: Float64Array) => {
    for (let j = 0; j < n; j++) x[j] = Math.min(Math.max(x[j] ?? 0, lo[j] ?? 0), hi[j] ?? 0)
  }
  const x = Float64Array.from(x0)
  clip(x)
  const raw = new Float64Array(m)
  const r = new Float64Array(m)
  const rt = new Float64Array(m)
  const J = new Float64Array(m * n) // column-major: column j at j * m
  fun(x, raw, false)
  let cost = robust(raw, r, o.fScale)
  let nfev = 1
  let lambda = 1e-3
  const g = new Float64Array(n)
  const JtJ = new Float64Array(n * n)
  const xn = new Float64Array(n)
  const rn = new Float64Array(m)
  while (nfev < o.maxNfev) {
    // the Jacobian of the robust residuals
    for (let j = 0; j < n; j++) {
      if (j === o.cheapFrom) fun(x, raw, false) // the cheap columns reuse the work of a full call at x
      const xj = x[j] ?? 0
      let h = EPS * Math.max(1, Math.abs(xj))
      if (xj + h > (hi[j] ?? 0)) h = -h
      x[j] = xj + h
      fun(x, raw, o.cheapFrom !== undefined && j >= o.cheapFrom)
      robust(raw, rt, o.fScale)
      x[j] = xj
      const col = j * m
      for (let i = 0; i < m; i++) J[col + i] = ((rt[i] ?? 0) - (r[i] ?? 0)) / h
    }
    for (let a = 0; a < n; a++) {
      const ca = a * m
      let s = 0
      for (let i = 0; i < m; i++) s += (J[ca + i] ?? 0) * (r[i] ?? 0)
      g[a] = s
      for (let b = 0; b <= a; b++) {
        const cb = b * m
        let t = 0
        for (let i = 0; i < m; i++) t += (J[ca + i] ?? 0) * (J[cb + i] ?? 0)
        JtJ[a * n + b] = t
        JtJ[b * n + a] = t
      }
    }
    // a parameter at a bound whose descent leaves the box is held for this step
    const free: number[] = []
    for (let j = 0; j < n; j++) {
      const gj = g[j] ?? 0
      if (((x[j] ?? 0) <= (lo[j] ?? 0) && gj > 0) || ((x[j] ?? 0) >= (hi[j] ?? 0) && gj < 0)) continue
      free.push(j)
    }
    let gnorm = 0
    for (const j of free) gnorm = Math.max(gnorm, Math.abs(g[j] ?? 0))
    if (gnorm < 1e-8 || free.length === 0) break
    let accepted = false
    let done = false
    while (nfev < o.maxNfev) {
      const k = free.length
      const A = new Float64Array(k * k)
      const d = new Float64Array(k)
      free.forEach((a, ia) => {
        free.forEach((b, ib) => {
          A[ia * k + ib] = JtJ[a * n + b] ?? 0
        })
        const diag = JtJ[a * n + a] ?? 0
        A[ia * k + ia] = diag + lambda * Math.max(diag, 1e-12)
        d[ia] = -(g[a] ?? 0)
      })
      if (!solve(A, d, k)) {
        lambda *= 4
        continue
      }
      xn.set(x)
      free.forEach((a, ia) => {
        xn[a] = (x[a] ?? 0) + (d[ia] ?? 0)
      })
      clip(xn)
      fun(xn, raw, false)
      const cn = robust(raw, rn, o.fScale)
      nfev++
      if (cn < cost) {
        let step = 0
        let size = 0
        for (let j = 0; j < n; j++) {
          const dx = (xn[j] ?? 0) - (x[j] ?? 0)
          step += dx * dx
          size += (x[j] ?? 0) * (x[j] ?? 0)
        }
        done = cost - cn < 1e-8 * cost || Math.sqrt(step) < 1e-8 * (1e-8 + Math.sqrt(size))
        x.set(xn)
        r.set(rn)
        cost = cn
        lambda = Math.max(lambda / 3, 1e-9)
        accepted = true
        break
      }
      lambda *= 2
      if (lambda > 1e12) break
    }
    o.onIteration?.(nfev, cost)
    if (!accepted || done) break
  }
  return { x, cost, nfev }
}
