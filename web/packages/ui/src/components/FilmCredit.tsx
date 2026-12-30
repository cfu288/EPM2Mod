import type { Film } from '../lib/films'

/** The credit for the film looks: fitted to film simulations of spektrafilm (CC BY-SA 4.0), Spectral Film LUT (MIT), Fujifilm Camera Profiles (CC BY-NC-SA 4.0), ThomasHMD's GR III measurements (CC BY-NC-SA 4.0) and the RawTherapee Film Simulation Collection (CC BY-SA 4.0). */
export function FilmCredit() {
  return (
    <p className="text-muted text-xs">
      The film simulations are derived from{' '}
      <a className="hover:text-ink underline" href="https://github.com/andreavolpato/spektrafilm">
        spektrafilm
      </a>{' '}
      by Andrea Volpato (CC BY-SA 4.0), from{' '}
      <a className="hover:text-ink underline" href="https://github.com/JanLohse/spectral_film_lut">
        Spectral Film LUT
      </a>{' '}
      by Jan Lohse (MIT), from{' '}
      <a className="hover:text-ink underline" href="https://github.com/abpy/FujifilmCameraProfiles">
        Fujifilm Camera Profiles
      </a>{' '}
      by abpy (
      <a className="hover:text-ink underline" href="https://creativecommons.org/licenses/by-nc-sa/4.0/">
        CC BY-NC-SA 4.0
      </a>
      ), from{' '}
      <a className="hover:text-ink underline" href="https://github.com/ThomasHMD/retro-ingenierie-boitiers">
        GR III measurements
      </a>{' '}
      by ThomasHMD (
      <a className="hover:text-ink underline" href="https://creativecommons.org/licenses/by-nc-sa/4.0/">
        CC BY-NC-SA 4.0
      </a>
      ) and from the{' '}
      <a className="hover:text-ink underline" href="https://rawpedia.rawtherapee.com/Film_Simulation">
        RawTherapee Film Simulation Collection
      </a>{' '}
      by Pat David, Pavlov Dmitry and Michael Ezra (
      <a className="hover:text-ink underline" href="https://creativecommons.org/licenses/by-sa/4.0/">
        CC BY-SA 4.0
      </a>
      ), modified by fitting to the Olympus E-PM2. Nostalgic Neg., Classic Neg., Bleach Bypass and Positive Film are for
      non-commercial use only. The first three are not made or endorsed by Fujifilm, and Positive Film is not made or
      endorsed by Ricoh. The film names of the RawTherapee collection only say which film a simulation approximates; the
      owners of those names do not make or endorse them.
    </p>
  )
}

/** The credit of a film whose source has its own license, under its name in a list; nothing for the others. */
export function FilmLicense({ film, className = 'text-muted' }: { film: Film; className?: string }) {
  if (!film.license) return null
  return (
    <span className={`block text-xs ${className}`}>
      From {film.medium} · {film.license}
    </span>
  )
}
