"""Where each film slot keeps its numbers in the firmware.

A film slot is an art-filter menu entry whose processing was made colour-only.
All addresses here are run-time addresses of E-PM2 firmware 1.6;
``BLOCK0_BASE`` turns them into payload offsets.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Run-time address of the first payload byte of block 0.
BLOCK0_BASE = 0x7E421020

#: A tone-curve table: 256 unsigned 16-bit values.
TABLE_ENTRIES = 256
TABLE_BYTES = 2 * TABLE_ENTRIES
#: Tone-curve values are 10-bit.
CURVE_POINTS = 1024

#: The record of the eight stock default tone tables.
DEFAULT_RECORD = 0x7E78B39C
RECORD_TABLES = 8

#: The stock "identity" look table, copied over the look tables of three slots.
IDENTITY_LOOK = 0x7E75B8F0

#: Hash table that selects the tone-curve handler by art code; entries are 8 bytes.
GAMMA_HASH = 0x7E78C154

# --------------------------------------------------------------------------
# The film slots beyond the first seven.
#
# The five other art entries (Grainy Film, Gentle Sepia, Dramatic Tone, Key
# Line, Watercolor) cannot keep their stored Picture Mode values because the
# firmware tests them in code. Each extra slot takes a hidden value (111-118)
# and a new art code while the stock filter keeps its own tables (focus
# peaking uses Key Line's).

#: The stock default handler of the tone-curve hash: an entry with key 0 is empty.
GAMMA_DEFAULT_HANDLER = 0x7E56B861
#: Entries in the tone-curve hash.
GAMMA_HASH_ENTRIES = 32
#: The key of an art code in the tone-curve hash is the code minus this.
GAMMA_KEY_BASE = 70

#: Jump tables that the image library reads with (art code - first code).
LOOK_JUMP = (0x7E78C8E4, 8)
SATURATION_JUMP = (0x7E78C514, 69)
SIX_AXIS_JUMP = (0x7E78C254, 9)
CHROMA_JUMP = (0x7E78AEA4, 69)

#: Tables with one entry per stored Picture Mode value 100 to 120.
FIRST_ART_VALUE = 100
#: art_GetFilterType: its jump table, and where a stub goes with the code in d2.
FILTER_TYPE_JUMP = 0x7E854A24
FILTER_TYPE_TAIL = 0x7E71BEA3
#: The two live-view functions: (still table, movie table, where a stub goes).
LIVE_VIEW = (
    (0x7E7FF05C, 0x7E7FF008, 0x7E6CC14E),
    (0x7E807880, 0x7E80782C, 0x7E6DBBC4),
)
#: The record code's class of a Picture Mode, and the entry "colour only".
KIND_JUMP = 0x7E8522AC
KIND_COLOUR_ONLY = 0x7E70DBF4
#: The EXIF writer's case per Picture Mode, and the case of Pop Art.
EXIF_JUMP = 0x7E852300
#: "Is this Picture Mode an art filter" of the shooting application, and its "yes".
IS_ART_JUMP = 0x7EBBAA10
IS_ART_YES = 0x7E9416F4

#: Hash tables with the stored Picture Mode as key (32 entries of key, target).
VALUE_HASH_ENTRIES = 32
COLOUR_TONE_HASH = 0x7EC4A864
MOVIE_TAG_HASH = 0x7E810200
RECORD_CLASS_HASH = 0x7E851A94
POP_ART_VALUE = 100

#: The Picture Mode value lists of settings 111, 509 and 510: 64 bytes per entry.
VALUE_LISTS = (0x7E844CC0, 0x7E846F40, 0x7E847400)
VALUE_LIST_STEP = 64
#: Lists "the Picture Mode is an art filter" of the same three settings: 8 bytes per entry.
ART_VALUE_LISTS = (0x7E818EFA, 0x7E82405E, 0x7E82417E)
ART_VALUE_LIST_STEP = 8
PICTURE_MODE_SETTING = 111
#: Place of the first art entry (Pop Art) in a Picture Mode value list.
FIRST_ART_PLACE = 7


@dataclass(frozen=True)
class BracketSites:
    """Where the three ART bracket routines hold a stored value as a constant.

    Attributes:
        addresses: the six byte addresses.
    """

    addresses: tuple[int, int, int, int, int, int]


@dataclass(frozen=True)
class ExtraSlot:
    """A film slot that gives its menu entry a hidden stored value.

    Attributes:
        entry: stock name of the menu entry.
        place: place of the entry in a Picture Mode value list (Pop Art is 7).
        stock_value: stored Picture Mode value of the stock entry.
        value: hidden stored value that the entry stores instead.
        art_code: new art code for still pictures, live view, and movies.
        bracket: constants of the ART bracket routines for the entry.
        preset_value: address of the stored value in that ART filter's preset.
    """

    entry: str
    place: int
    stock_value: int
    value: int
    art_code: int
    bracket: BracketSites
    preset_value: int


#: The extra film slots, in menu order.
EXTRA_SLOTS: tuple[ExtraSlot, ...] = (
    ExtraSlot(
        "Grainy Film",
        place=11,
        stock_value=104,
        value=111,
        art_code=94,
        bracket=BracketSites(
            (0x7EA76424, 0x7EA76443, 0x7EA9536D, 0x7EA9538D, 0x7E5A7665, 0x7E5A7A2E)
        ),
        preset_value=0x7E82B810,
    ),
    ExtraSlot(
        "Gentle Sepia",
        place=15,
        stock_value=108,
        value=112,
        art_code=98,
        bracket=BracketSites(
            (0x7EA764C6, 0x7EA764E6, 0x7EA9540D, 0x7EA9542D, 0x7E5A76FE, 0x7E5A7AFB)
        ),
        preset_value=0x7E82C1C0,
    ),
    ExtraSlot(
        "Dramatic Tone",
        place=16,
        stock_value=109,
        value=114,
        art_code=144,
        bracket=BracketSites(
            (0x7EA764EF, 0x7EA7650E, 0x7EA95435, 0x7EA95455, 0x7E5A7725, 0x7E5A7B18)
        ),
        preset_value=0x7E82C4F8,
    ),
    ExtraSlot(
        "Key Line",
        place=17,
        stock_value=119,
        value=115,
        art_code=156,
        bracket=BracketSites(
            (0x7EA76517, 0x7EA76537, 0x7EA9545D, 0x7EA9547C, 0x7E5A774C, 0x7E5A7B6E)
        ),
        preset_value=0x7E82C830,
    ),
    ExtraSlot(
        "Watercolor",
        place=18,
        stock_value=120,
        value=118,
        art_code=159,
        bracket=BracketSites(
            (0x7EA76540, 0x7EA7655F, 0x7EA95484, 0x7EA954A3, 0x7E5A776F, 0x7E5A7B9C)
        ),
        preset_value=0x7E82CB68,
    ),
)
