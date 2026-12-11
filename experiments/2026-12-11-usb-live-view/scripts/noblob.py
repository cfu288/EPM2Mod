"""noblob.py BLOCK0 OUTDIR: make the two 512-byte memload blobs that switch off the movie card writes (ENCODER-NO-CARD.md).

BLOCK0 is block 0 of the image on the camera (``emulator/emu-run --blocks data/builds/NAME.json`` prints its folder;
the file is ``block0_0100.bin``), so the blob holds that build's bytes, not stock. Each blob is the 512 bytes at its
address with one 7-byte call to ``fileif_fwrite`` 0x7E5C5339 replaced by ``mov dN,d0`` and six ``nop``: the writer
then reports a full write without writing.

    P1.BIN at 0x7E6D70A0: QT_FILE writer, call at 0x7E6D70C6 (size in d2) -> 88 cb cb cb cb cb cb
    P2.BIN at 0x7E6F26C0: MOV_FILE writer, call at 0x7E6F274C (size in d3) -> 8c cb cb cb cb cb cb

Refuses (exit 1) when a call site does not hold the stock call. Prints each blob's sha256 for data/cam/allow.json.
Research code.
"""

import hashlib
import sys
from pathlib import Path

BASE = 0x7E421020
CALL = {0x7E6D70C6: "dd73e2eeff0018", 0x7E6F274C: "dded2bedff0018"}
BLOBS = [("P1.BIN", 0x7E6D70A0, 0x7E6D70C6, "88"), ("P2.BIN", 0x7E6F26C0, 0x7E6F274C, "8c")]


def main(block0: Path, out: Path) -> int:
    """Write the blobs; 1 when a call site is not the stock call."""
    image = block0.read_bytes()
    out.mkdir(parents=True, exist_ok=True)
    for name, address, site, move in BLOBS:
        blob = bytearray(image[address - BASE : address - BASE + 512])
        at = site - address
        if blob[at : at + 7].hex() != CALL[site]:
            print(f"{name}: 0x{site:08X} holds {blob[at:at + 7].hex()}, not the stock call {CALL[site]}")
            return 1
        blob[at : at + 7] = bytes.fromhex(move + "cb" * 6)
        (out / name).write_bytes(blob)
        print(f"{name} 0x{address:08X} 512 sha256 {hashlib.sha256(blob).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
