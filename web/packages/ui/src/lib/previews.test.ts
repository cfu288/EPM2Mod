// The emulator's preview pictures are committed (web/scripts/render_previews.py makes them): a film added to the
// catalogue without its picture fails here, not on the page.
import { films, slots } from './films'
import { hasPreview } from './previews'

describe('the preview pictures', () => {
  it('cover every catalogue film and every ART entry', () => {
    expect(films.filter((film) => !hasPreview(`name/${film.id}`)).map((film) => film.id)).toEqual([])
    expect(slots.filter((slot) => !hasPreview(`menu/art${String(slot.art)}`)).map((slot) => slot.art)).toEqual([])
  })
})
