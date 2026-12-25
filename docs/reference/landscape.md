# Olympus custom firmware landscape

EPM2Mod works only on the Olympus PEN E-PM2, so this page lists known custom firmware projects for other Olympus and OM SYSTEM cameras and the features each adds. Use it to find a project for your camera or another codebase to study, or check the [README](../../README.md) for EPM2Mod itself and the [model matrix](model-matrix.md) for technical details by TruePic, Olympus's image processor.

![A timeline of Olympus and OM SYSTEM cameras that have custom firmware projects, one lane per TruePic generation, from the E-P1 in 2009 to the OM-5 Mark II in 2025](../images/landscape.png)

The timeline and table below reflect projects known as of 2026-12-21. They come from these sources:

- Projects on GitHub
- The [OM Firmware Atlas](https://xulfr.github.io/om-firmware-atlas/)
- Caduceus's [list of ports](https://github.com/cakelesscoder/caduceus-ep7/blob/main/docs/BODIES.md)
- [Camera Firmware Hacks](https://camerafirmwarehacks.com/olympus)
- 43rumors roundups on [2026-11-21](https://www.43rumors.com/new-mft-hacking-roundup-e-pm2-gains-focus-peaking-e-p7-gets-150mbps-4k-and-more-om-3-upgrades/), [2026-11-27](https://www.43rumors.com/micro-four-thirds-hacking-update-new-film-controls-focus-stacking-and-more/), and [2026-12-12](https://www.43rumors.com/one-article-to-rule-them-all-here-are-all-the-om-hacking/)

[db firmware](https://db-firmware-support.vercel.app/en) ([releases](https://github.com/azqeurio/om-c-firmware/releases)) patches 24 bodies from the E-M5 to the OM-5 Mark II (excluding the E-PM2) and is not repeated in each row below.

| Announced | Camera | TruePic | Projects |
|---|---|---|---|
| 2009 | E-P1 | V | [pen-ep-mods](https://github.com/Ilia/pen-ep-mods), [ep1-no-ibis-mod](https://github.com/MrJoshMurray/ep1-no-ibis-mod), [ep1-film-mod](https://github.com/MrJoshMurray/ep1-film-mod) |
| 2009 | E-P2 | V | [pen-ep-mods](https://github.com/Ilia/pen-ep-mods) |
| 2011 | E-PL2 | V | [epl2-mod](https://github.com/citymacro/epl2-mod) |
| 2011 | E-P3 | VI | [pen-ep-mods](https://github.com/Ilia/pen-ep-mods) |
| 2011 | E-PL3 | VI | [fovea](https://github.com/leanderkuehnel0/fovea), [Fovea-Film](https://github.com/ofo10/Fovea-Film), [E-PL3 research](https://github.com/sympho-ru/olympus-e-pl3-research) (research only) |
| 2012 | E-M5 | VI | [Mark One](https://github.com/superhighfives/mark-one), [em5-shutter-fix](https://github.com/skykery/em5-shutter-fix) |
| 2012 | E-PM2 | VI | **EPM2Mod** |
| 2013 | E-M1 | VII | [em1-fwmod](https://github.com/HolmHaensel/em1-fwmod), [em1-mft-dual-is](https://github.com/elenhinan/em1-mft-dual-is) |
| 2013 | E-P5 | VI | [E-P5 film simulation](https://github.com/thrains0220-byte/ep5-fw-reverse) |
| 2014 | E-M10 | VII | [om10mi-mods](https://meghnus.github.io/om10mi-mods/lut/), [em10-fw](https://github.com/cmdada/em10-fw), [E-M10 research](https://github.com/meukmachine/em10_mk1) (research only), [em10_1](https://github.com/matozoid/em10_1) (research only), [EM10-OpenFW](https://github.com/CoralHymn/EM10-OpenFW) (research only) |
| 2015 | E-M5 Mark II | VII | [Caduceus port](https://github.com/yogihybo/Olympus-EM5ii-Firmware), [E-M5 II research](https://github.com/harshmandan/em5ii-fw) (research only) |
| 2015 | E-M10 Mark II | VII | [fenykl](https://github.com/atx/fenykl), [fovea](https://github.com/leanderkuehnel0/fovea), [em10ii-look-lab](https://github.com/LoopLin/em10ii-look-lab) |
| 2016 | PEN-F | VII | [PEN-F HSL](https://github.com/fishcu/oly_fw_analysis/releases), [Caduceus port](https://github.com/Jezzman12/caduceus-penf) |
| 2016 | E-PL8 | VII | [E-PL8 film simulation](https://github.com/myxro/Olympus-E-PL8-firmware-modifying) |
| 2016 | E-M1 Mark II | VIII | [Caduceus port](https://github.com/emudojo/caduceus) (research only), [em12-firmware](https://github.com/jinl1874/em12-firmware), [em1ii-final-mod](https://github.com/Rezurmas/em1ii-final-mod) |
| 2017 | E-M10 Mark III | VIII | [battery icon fix](https://github.com/adrian3/olympus-e-m10-mark-iii-battery-icon-fix), [OMD Add-on Firmware](https://github.com/pongallery/OMD-Add-on-Firmware) |
| 2018 | E-PL9 | VIII | [epl9-lab](https://github.com/RemeraLl1/epl9-lab) (research only), [Caduceus port](https://github.com/JuiceLee999/caduceus-epl9) (research only) |
| 2019 | E-M1X | VIII | [em1x-mod](https://github.com/bk2gf59w5d-ui/em1x-mod/releases) |
| 2019 | E-M5 Mark III | VIII | [E-M5 III notes](https://github.com/nsud-dev/olympus-firmware-notes) (research only) |
| 2020 | E-M1 Mark III | IX | [E-M1 III Mod Builder](https://github.com/dfeldt91-blip/E-M1-Miii/releases), [E-M1 III research](https://github.com/nivag8899/olympus-em1m3-research) (research only), [open-em1m3](https://github.com/Cribug2022/open-em1m3) |
| 2020 | E-M10 Mark IV | VIII | [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV) |
| 2021 | E-P7 | VIII | [Caduceus](https://cakelesscoder.github.io/caduceus-ep7/), [firmware-ep7](https://github.com/phocean/omsystem-ep7), [om-usb](https://github.com/r-hg/om-usb), [E-P7 Film Hack](https://github.com/ZakuZakuu/ep7-film-hack) (research only) |
| 2022 | OM-1 | X | [OM Startrack](https://github.com/kingoflolz/om-startrack/releases) |
| 2022 | OM-5 | IX | [Caduceus port](https://github.com/tadejs/caduceus-om5) (research only), [OM-5 patches](https://github.com/przestaw/OM-5-firmware-patches) (research only) |
| 2024 | OM-1 Mark II | X | [OM Startrack](https://github.com/kingoflolz/om-startrack/releases) |
| 2025 | OM-3 | X | [Caduceus](https://androidfanman.github.io/caduceus-om3/), [Nostalgia-OM](https://github.com/SengokuCola/Nostalgia-OM/releases) |
| 2025 | OM-5 Mark II | IX | [Caduceus](https://xulfr.github.io/caduceus-om5/), [OMKit](https://github.com/necrostaz/omkit/releases), [JP English research](https://github.com/aabramovsky/om5-ii-jp-english-research) (research only) |

Projects for Olympus cameras outside Micro Four Thirds are not on the timeline:

- [EXSpark](https://github.com/FamousMaslina/EXSpark) adds 10-bit RAW, manual exposure, and Lua scripts to the C-2 compact.
- [Olympus_E-500](https://github.com/KingArthur10/Olympus_E-500) adds long AE brackets to the E-500 Four Thirds DSLR.
- [xz1-childlock](https://github.com/xx25/xz1-childlock) adds a child lock to the XZ-1 compact.
- [TG-7 Unlocked](https://github.com/norcms/tg7-unlocked) puts an M mode in place of A mode on the TG-7.

Announcement years in the timeline and table come from these sources:

- [E-P1 to E-M10 Mark IV (OM Firmware Atlas)](https://github.com/xulfr/om-firmware-atlas/blob/main/docs/truepic-generations.md)
- [E-PL3](https://petapixel.com/2011/06/30/olympus-announces-three-new-pens-the-e-p3-e-pl3-and-e-pm1/)
- [E-PM2](https://www.bgr.com/general/olympus-pen-e-pl5-and-e-pm2-release-date-october/)
- [PEN-F](https://old.imaging-resource.com/news/2016/01/27/brains-meets-beauty-new-olympus-pen-f-offers-premium-design-with-a-healthy)
- [E-M5 Mark II](https://www.engadget.com/2015/02/05/olympus-om-d-e-m5-mark-ii/)
- [E-M10 Mark II](https://photorumors.com/2015/08/25/olympus-om-d-e-m10-mark-ii-camera-officially-announced/)
- [E-M1X](https://www.sansmirror.com/newsviews-2/newsviews/2019-mirrorless-camera/jan-mar-2019-mirrorless/olympus-introduces-pro-e.html)
- [E-M5 Mark III](https://newsshooter.com/2019/10/17/olympus-releases-om-d-e-m5-mark-iii)
- [E-P7](https://old.imaging-resource.com/news/2021/06/09/olympus-announces-pen-e-p7-camera-for-international-markets)
- [OM-1](https://petapixel.com/2022/02/14/om-digital-unveils-om-1-camera-with-a-new-sensor-and-quad-pixel-af)
- [OM-5](https://www.photographyblog.com/news/om_system_om_5)
- [OM-1 Mark II](https://www.capturemag.com.au/news/om-system-announces-om-1-mark-ii)
- [OM-3](https://petapixel.com/2025/02/05/om-system-om-3-is-a-stylish-more-fun-om-1-ii-with-nearly-all-the-performance)
- [OM-5 Mark II](https://petapixel.com/2025/06/16/the-om-system-om-5-mark-ii-is-a-refined-compact-travel-camera)

## Features by generation

This table compares stock camera features against what custom firmware adds across TruePic generations. Each cell lists stock status first (`Yes`, `Some bodies`, `No`, or `Unknown`), followed by `+` and any mods that add it. In the `VI` column, stock status is the E-PM2's. For requirements, evidence, and manual links, see the [model matrix](model-matrix.md#2-features-by-generation).

![Features by generation: what each TruePic generation has by default, and what mods add on top](../images/features-by-generation.png)

| Feature | VI (E-PM2) | VII | VIII | IX | X |
|---|---|---|---|---|---|
| Focus peaking | No + EPM2Mod | Yes | Yes | Yes | Yes |
| Wi-Fi | No | Yes | Yes | Yes | Yes |
| Interval shooting | No + EPM2Mod | Yes | Yes | Yes | Yes |
| Level gauge | No + EPM2Mod | Yes | Yes | Yes | Yes |
| ART BKT in RAW Data Edit | No + EPM2Mod | Yes | Yes | Yes | Yes |
| ISO LOW (about ISO 100) | No + EPM2Mod (not released) | Yes | Yes | Yes | Yes |
| Silent shutter | No | Some bodies | Yes | Yes | Yes |
| High Res Shot | No | Some bodies | Some bodies | Yes | Yes |
| Spot metering at the AF point | No + EPM2Mod | Some bodies | Some bodies | Yes | Yes |
| 1/8000 s mechanical shutter | No | Some bodies | Some bodies | Yes | Yes |
| Log or flat movie profile | No | No + em10-fw | Some bodies + Caduceus | Yes | Yes |
| Live ND | No | No | Some bodies + Caduceus | Yes | Yes |
| Pro Capture | No | No + fenykl (E-M10 II) | Some bodies | Yes | Yes |
| Snap focus (Preset MF) | No + EPM2Mod | No | Some bodies | Yes | Yes |
| Tethering | No | Some bodies | Some bodies | Yes | Some bodies |
| Light Box | No + EPM2Mod | Yes | Some bodies | Some bodies | No |
| Lowest shutter speed for Auto ISO | No + EPM2Mod | Some bodies + db firmware | No + db firmware, Caduceus | Yes | Yes |
| 12-color editing, photos | No | Some bodies + PEN-F HSL | Some bodies + Caduceus | No + Caduceus, OMKit | Some bodies + Caduceus |
| 12-color editing, live view and movie | No | Some bodies | Some bodies + Caduceus | No + OMKit | Some bodies + Caduceus |
| Longer movie limit | No | No + om10mi-mods | No + Caduceus, em1x-mod | No + E-M1 III Mod Builder | Yes |
| 10-bit movie | No | No | No | No | Yes |
| Grain and other per-pixel effects | No | No + em10-fw | No + Caduceus | No + OMKit | Some bodies + Caduceus |
| Focus stacking with any lens | No | Some bodies | No + em1x-mod, Caduceus port | No + E-M1 III Mod Builder, open-em1m3 | No + db firmware |
| Film simulations | No + EPM2Mod | No + om10mi-mods, Caduceus port (E-M5 II, PEN-F), E-PL8 film simulation | No + Caduceus, db firmware | No + Caduceus, OMKit, open-em1m3, db firmware | No + Caduceus, Nostalgia-OM, db firmware |
| Looks or code from the card | No + EPM2Mod, fovea (E-PL3) | No + fenykl (E-M10 II), Caduceus port (PEN-F) | No + Caduceus | No + OMKit, Caduceus | No + Caduceus |
| Aperture ring (Panasonic lenses) | No | No + db firmware | No + db firmware | No + db firmware | No + db firmware |
| Star tracking | No | No | No | No | No + OM Startrack |
| Start-up with a broken stabilizer (Disable IBIS) | No + EPM2Mod | No | No | No | No |

## Why EPM2Mod is not a fork

EPM2Mod is an independent implementation that draws ideas from other projects. Writing it from scratch was easier than porting because TruePic VI has a different color engine.

## Projects that use EPM2Mod

Other camera projects reuse parts of EPM2Mod's code and patches:

- [pen-ep-mods](https://github.com/Ilia/pen-ep-mods) ports EPM2Mod's Disable IBIS edits to the E-P1, E-P2, and E-P3. It also ports EPM2Mod's film simulation build to the E-P3. Its E-P1 builds add focus peaking and film simulations from the card and are marked tested on a camera.
- [ep1-no-ibis-mod](https://github.com/MrJoshMurray/ep1-no-ibis-mod) is a Disable IBIS mod for the E-P1 using EPM2Mod's container code.
