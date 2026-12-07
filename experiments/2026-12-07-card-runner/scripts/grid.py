"""grid.py OUT.png IN.png...: the screenshots side by side, three per row, at half size. Research code."""
import sys
from PIL import Image
ims = [Image.open(f) for f in sys.argv[2:]]
w, h = ims[0].size
o = Image.new("RGB", (w * 3, h * ((len(ims) + 2) // 3)))
for i, im in enumerate(ims):
    o.paste(im, ((i % 3) * w, (i // 3) * h))
o.resize((o.width // 2, o.height // 2)).save(sys.argv[1])
