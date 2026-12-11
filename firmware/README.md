# Firmware binaries

Firmware `.BIN` files are git-ignored while `SHA256SUMS` is tracked. Verify local copies with:

```bash
cd firmware && sha256sum -c SHA256SUMS
```

| Path | Source |
|---|---|
| `stock/E-PM2/OLY_E_101_{1101,1203,1300,1400,1501,1600}_0000_0000.BIN` | `github.com/thrains0220-byte/ep5-fw-reverse` `firmware/pre_fix/*.BIN.lzma` (matches its `MANIFEST.sha256`) |

**To download stock E-PM2 v1.6 firmware, run `uv run epm2mod repo fetch-stock`.** It queries OM Digital Solutions' updater catalog (`fw01.om-digitalsolutions.net/ww_inform/fcache.do` with `hard_code` `OLYE101000000000`) and verifies the sha256 (`34d339ac…c3e300`, verified 2026-11-13). Older versions are not served there. For verification details, see [docs/dev/verification.md](../docs/dev/verification.md).

## Removed E-PL5 reference

The E-PL5 v1.6 file (`OLY_E_100_1600_0000_0000.BIN`) was used only to cross-check E-PM2 files ([docs/dev/verification.md](../docs/dev/verification.md)) and was deleted on 2026-11-08 so no `E100…` file sits near flashable builds. To repeat the cross-check, download it outside `build/` and verify sha256 `1355c2b8beaaae348654a208e1c0220a9a9273bd88dac408fd6fd01a0ccd0c01`. Never copy an E-PL5 file to your camera's SD card.
