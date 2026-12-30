"""The built-in edits and the addresses of the build raw-edit-probe-2. Numbers only, so a computer without the assembler can
read them (mkspec.py builds with them, camera_run.py runs and judges with them)."""

BASE_BUILD, BUILD, LABEL = "webcam-19", "raw-edit-probe-2", "2027.03.26"
RAM = 0xBE4F7800  # free memory behind the card runner's and the frame list's, through the uncached view
STAR, SOFT = (
    0x7E856DC8,
    0x7E857E5C,
)  # the pass tables of Star Light and Soft Focus: {done before, not yet done, function}
ENLARGE, SOFT_ADD = 0x7E7218C0, 0x7E721A55
STANDARD, FILM = 0x7E78B884, 0x7EE40728  # the words that name the color table
# Color: every second color with the other sign; only blue; one record with signed curve levels behind Olympus's first group of
# regions, in place of one record in each group with Olympus's regions off. Grain; its second half with a negative weight.
# Halation: the bright areas in red.
EVERY_SECOND, BLUE, GRAIN, HALO, TINT, SIGNED, CANCEL = 1, 2, 4, 8, 16, 64, 128
#: What each value of setting 293 does: ((hue, saturation, luminance), flags, weight of the grain, of the glow and of the picture
#: under the grain (of 256), brightness where the glow starts).
VARIANTS = (
    ((5, -4, 3), EVERY_SECOND, 0, 0, 256, 0),
    ((0, -5, 0), 0, 0, 0, 256, 0),
    ((-5, 0, -5), 0, 0, 0, 256, 0),
    ((0, 0, -5), BLUE, 0, 0, 256, 0),
    ((5, -4, 3), EVERY_SECOND | SIGNED, 0, 0, 256, 0),
    ((0, -5, 0), SIGNED, 0, 0, 256, 0),
    ((0, 0, -5), BLUE | SIGNED, 0, 0, 256, 0),
    ((0, 0, 0), HALO | TINT, 0, 128, 256, 200),
    ((0, 0, 0), HALO | TINT, 0, 256, 256, 200),
    ((0, 0, 0), HALO | TINT, 0, 256, 256, 150),
    ((0, 0, 0), GRAIN, 64, 0, 243, 0),
    ((0, 0, 0), GRAIN | CANCEL, 64, 0, 256, 0),
    ((5, -4, 3), EVERY_SECOND | GRAIN | HALO | TINT, 64, 128, 256, 170),
)
