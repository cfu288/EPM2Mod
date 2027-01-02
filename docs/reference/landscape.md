# Olympus custom firmware landscape

EPM2Mod works only on the Olympus PEN E-PM2, so this page lists known custom firmware projects for other Olympus and OM SYSTEM cameras and the features each adds. Use it to find a project for your camera or another codebase to study, or check the [README](../../README.md) for EPM2Mod itself and the [model matrix](model-matrix.md) for technical details by TruePic, Olympus's image processor.

![A timeline of Olympus and OM SYSTEM cameras that have custom firmware projects, one lane per TruePic generation, from the E-P1 in 2009 to the OM-5 Mark II in 2025](../images/landscape.png)

The timeline and table below reflect projects known as of 2027-01-02. They come from these sources:

- Projects on GitHub
- The [OM Firmware Atlas](https://xulfr.github.io/om-firmware-atlas/)
- Caduceus's [list of ports](https://github.com/cakelesscoder/caduceus-ep7/blob/main/docs/BODIES.md)
- [Camera Firmware Hacks](https://camerafirmwarehacks.com/olympus)
- 43rumors roundups on [2026-11-21](https://www.43rumors.com/new-mft-hacking-roundup-e-pm2-gains-focus-peaking-e-p7-gets-150mbps-4k-and-more-om-3-upgrades/), [2026-11-27](https://www.43rumors.com/micro-four-thirds-hacking-update-new-film-controls-focus-stacking-and-more/), [2026-12-12](https://www.43rumors.com/one-article-to-rule-them-all-here-are-all-the-om-hacking/), and [2026-12-23](https://www.43rumors.com/micro-four-thirds-hacks-roundup-pen-panoramas-e-m1-ii-shutter-angle-and-lumix-open-gate/)

[db firmware](https://db-firmware-support.vercel.app/en) ([releases](https://github.com/azqeurio/om-c-firmware/releases)) patches 24 bodies from the E-M5 to the OM-5 Mark II (excluding the E-PM2) and is not repeated in each row below.

| Announced | Camera | TruePic | Projects |
|---|---|---|---|
| 2009 | E-P1 | V | [pen-ep-mods](https://github.com/Ilia/pen-ep-mods), [ep1-no-ibis-mod](https://github.com/MrJoshMurray/ep1-no-ibis-mod), [ep1-film-mod](https://github.com/MrJoshMurray/ep1-film-mod), [Nostalgia-OM](https://github.com/SengokuCola/Nostalgia-OM/releases) |
| 2009 | E-P2 | V | [pen-ep-mods](https://github.com/Ilia/pen-ep-mods), [oly-film](https://github.com/tcm21/oly-film) |
| 2010 | E-PL1 | V | [EPL1Mod](https://github.com/Olypolybius/EPL1Mod) |
| 2011 | E-PL2 | V | [epl2-mod](https://github.com/citymacro/epl2-mod) |
| 2011 | E-P3 | VI | [pen-ep-mods](https://github.com/Ilia/pen-ep-mods) |
| 2011 | E-PL3 | VI | [fovea](https://github.com/leanderkuehnel0/fovea), [Fovea-Film](https://github.com/ofo10/Fovea-Film), [E-PL3 research](https://github.com/sympho-ru/olympus-e-pl3-research) (research only) |
| 2012 | E-M5 | VI | [Mark One](https://github.com/superhighfives/mark-one), [em5-shutter-fix](https://github.com/skykery/em5-shutter-fix), [CadOS](https://github.com/jbierling/CadOS-EM5I), [Olymging Recipe](https://github.com/gguram/Olymging_Recipe) (research only) |
| 2012 | E-PM2 | VI | **EPM2Mod** |
| 2013 | E-M1 | VII | [em1-fwmod](https://github.com/HolmHaensel/em1-fwmod), [em1-mft-dual-is](https://github.com/elenhinan/em1-mft-dual-is), [Olymging Recipe](https://github.com/gguram/Olymging_Recipe) (research only) |
| 2013 | E-P5 | VI | [E-P5 film simulation](https://github.com/thrains0220-byte/ep5-fw-reverse) (research only) |
| 2014 | E-M10 | VII | [om10mi-mods](https://meghnus.github.io/om10mi-mods/lut/), [em10brew](https://github.com/em10brew), [Latent](https://github.com/Toronado84/latent-em10), [E-M10 research](https://github.com/meukmachine/em10_mk1) (research only), [EM10-OpenFW](https://github.com/CoralHymn/EM10-OpenFW) (research only) |
| 2015 | E-M5 Mark II | VII | [Olympus-EM5ii-Firmware](https://github.com/yogihybo/Olympus-EM5ii-Firmware), [Olymging Recipe](https://github.com/gguram/Olymging_Recipe), [E-M5 II research](https://github.com/harshmandan/em5ii-fw) (research only) |
| 2015 | E-M10 Mark II | VII | [fenykl](https://github.com/atx/fenykl), [fovea](https://github.com/leanderkuehnel0/fovea), [em10ii-look-lab](https://github.com/LoopLin/em10ii-look-lab), [Caduceus-EM10II](https://github.com/jbierling/Caduceus-EM10II), [fenykl film recipes](https://github.com/Jakob-zett/fenykl-film-recipes), [Olymging Recipe](https://github.com/gguram/Olymging_Recipe) |
| 2016 | PEN-F | VII | [PEN-F HSL](https://github.com/fishcu/oly_fw_analysis/releases), [caduceus-penf](https://github.com/Jezzman12/caduceus-penf), [PEN-F Live ND](https://github.com/kittycatphoto/oly_fw_pen-f), [PEN-F tone and grain](https://github.com/kterui9019/oly_fw_analysis) |
| 2016 | E-PL8 | VII | [E-PL8 film simulation](https://github.com/myxro/Olympus-E-PL8-firmware-modifying), [Asclepius](https://github.com/ClockworkIdiot/Asclepius_E-PL8) |
| 2016 | E-M1 Mark II | VIII | [emudojo/caduceus](https://github.com/emudojo/caduceus) (research only), [em12-firmware](https://github.com/jinl1874/em12-firmware), [em1ii-final-mod](https://github.com/Rezurmas/em1ii-final-mod), [Olymging Recipe](https://github.com/gguram/Olymging_Recipe), [em1-2-firmware-hack](https://github.com/muen-labs/em1-2-firmware-hack) |
| 2017 | E-M10 Mark III | VIII | [battery icon fix](https://github.com/adrian3/olympus-e-m10-mark-iii-battery-icon-fix), [OMD Add-on Firmware](https://github.com/pongallery/OMD-Add-on-Firmware) |
| 2018 | E-PL9 | VIII | [epl9-lab](https://github.com/RemeraLl1/epl9-lab) (research only), [caduceus-epl9](https://github.com/JuiceLee999/caduceus-epl9) (research only) |
| 2019 | E-M1X | VIII | [em1x-mod](https://github.com/bk2gf59w5d-ui/em1x-mod/releases), [Caduceus-EM1X](https://github.com/jbierling/Caduceus-EM1X) |
| 2019 | E-M5 Mark III | VIII | [E-M5 III notes](https://github.com/nsud-dev/olympus-firmware-notes) (research only), [Olymging Recipe](https://github.com/gguram/Olymging_Recipe) (research only) |
| 2020 | E-M1 Mark III | IX | [E-M1 III research](https://github.com/nivag8899/olympus-em1m3-research) (research only), [open-em1m3](https://github.com/Cribug2022/open-em1m3), [E-M1 III Mod Builder](https://github.com/dfeldt91-blip/E-M1-Miii/releases) |
| 2020 | E-M10 Mark IV | VIII | [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV) |
| 2021 | E-P7 | VIII | [Caduceus](https://cakelesscoder.github.io/caduceus-ep7/), [omsystem-ep7](https://github.com/phocean/omsystem-ep7), [om-usb](https://github.com/r-hg/om-usb), [EP7HSL](https://github.com/JDui/oly_fw_analysis_ep7), [E-P7 Film Hack](https://github.com/ZakuZakuu/ep7-film-hack) (research only) |
| 2022 | OM-1 | X | [OM Startrack](https://github.com/kingoflolz/om-startrack/releases), [OM-1 color profiles](https://github.com/BlueRibbonBeer/om1-color-profiles), [Nostalgia-OM1](https://github.com/BlueRibbonBeer/Nostalgia-OM1) |
| 2022 | OM-5 | IX | [caduceus-om5](https://github.com/tadejs/caduceus-om5) (research only), [OM-5 patches](https://github.com/przestaw/OM-5-firmware-patches) (research only), [om5fake2](https://github.com/BubbleTea007/om5fake2) |
| 2024 | OM-1 Mark II | X | [OM Startrack](https://github.com/kingoflolz/om-startrack/releases) |
| 2025 | OM-3 | X | [caduceus-om3](https://androidfanman.github.io/caduceus-om3/), [Nostalgia-OM](https://github.com/SengokuCola/Nostalgia-OM/releases), [OM-3 Minigames](https://github.com/WaltNara/om3-minigame), [OM-3 Film Camera](https://github.com/carved-duck/om3-film-camera), [OM-Cine](https://github.com/Don-Tat/om-cine) (research only) |
| 2025 | OM-5 Mark II | IX | [caduceus-om5](https://xulfr.github.io/caduceus-om5/), [OMKit](https://github.com/necrostaz/omkit/releases), [JP English research](https://github.com/aabramovsky/om5-ii-jp-english-research) (research only) |

Projects for Olympus cameras outside Micro Four Thirds are not on the timeline:

- [EXSpark](https://github.com/FamousMaslina/EXSpark) adds 10-bit RAW, manual exposure, and Lua scripts to the C-2 and D-230 compacts. It adds 10-bit RAW, higher ISO settings, and focus peaking to the C-720 Ultra Zoom compact.
- [REVIVEE300](https://github.com/webnovel-web/REVIVEE300) develops RAW photos into film looks in the E-300 Four Thirds DSLR.
- [Olympus_E-500](https://github.com/KingArthur10/Olympus_E-500) adds long AE brackets to the E-500 Four Thirds DSLR.
- [xz1-childlock](https://github.com/xx25/xz1-childlock) adds a child lock to the XZ-1 compact.
- [oly-film](https://github.com/tcm21/oly-film) adds film simulations and film grain to the XZ-1 compact. It also has a version for the E-P2.
- [TG-7 Unlocked](https://github.com/norcms/tg7-unlocked) puts an M mode in place of A mode on the TG-7.

Announcement years in the timeline and table come from these sources:

- [E-P1 to E-M10 Mark IV (OM Firmware Atlas)](https://github.com/xulfr/om-firmware-atlas/blob/main/docs/truepic-generations.md)
- [E-PL1](https://www.engadget.com/2010-02-03-olympus-intros-600-12-3-megapixel-pen-e-pl1-micro-four-thirds-c.html)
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
| Focus peaking | No + EPM2Mod, CadOS (E-M5), fovea (E-PL3) | Yes | Yes | Yes | Yes |
| Wi-Fi | No | Yes | Yes | Yes | Yes |
| Interval shooting | No + EPM2Mod | Yes | Yes | Yes | Yes |
| Level gauge | No + EPM2Mod | Yes | Yes | Yes | Yes |
| ART BKT in RAW Data Edit | No + EPM2Mod | Yes | Yes | Yes | Yes |
| ISO LOW (about ISO 100) | No + EPM2Mod (not released) | Yes | Yes | Yes | Yes |
| Silent shutter | No | Some bodies + Asclepius (E-PL8) | Yes | Yes | Yes |
| High Res Shot | No | Some bodies | Some bodies + Caduceus, Caduceus-EM10IV, Olymging Recipe (E-M1 II, handheld) | Yes | Yes |
| Spot metering at the AF point | No + EPM2Mod | Some bodies | Some bodies + Caduceus | Yes | Yes |
| 1/8000 s mechanical shutter | No | Some bodies | Some bodies | Yes | Yes |
| Log or flat movie profile | No | No + em10brew | Some bodies + Caduceus, Caduceus-EM10IV | Yes | Yes |
| Live ND | No | No + PEN-F Live ND | Some bodies + Caduceus, Caduceus-EM10IV, Olymging Recipe (E-M1 II) | Yes | Yes |
| Pro Capture | No | No + fenykl (E-M10 II), fovea (E-M10 II), Caduceus-EM10II | Some bodies + Caduceus, Caduceus-EM10IV | Yes | Yes |
| Snap focus (Preset MF) | No + EPM2Mod | No + Olympus-EM5ii-Firmware | Some bodies + Caduceus-EM10IV | Yes | Yes |
| One button steps through all saved Mysets | No + EPM2Mod (not released) | No | No + Caduceus-EM10IV | No | No |
| Mysets linked to a lens | No + EPM2Mod (not released) | No | No | No | No |
| Tethering | No + EPM2Mod | Some bodies | Some bodies + om-usb (E-P7) | Yes | Some bodies |
| Webcam over USB | No + EPM2Mod, Mark One (E-M5) | Some bodies | Some bodies | Yes | Some bodies |
| Light Box | No + EPM2Mod | Yes | Some bodies | Some bodies | No |
| Lowest shutter speed for Auto ISO | No + EPM2Mod, db firmware (E-M5) | Some bodies + db firmware, Asclepius (E-PL8) | No + db firmware, Caduceus | Yes | Yes |
| 12-color editing, photos | No + EPM2Mod (8 colors, RAW photos, not released) | Some bodies + PEN-F HSL, caduceus-penf, Asclepius (E-PL8), om10mi-mods, Olympus-EM5ii-Firmware | Some bodies + Caduceus, db firmware, em12-firmware (E-M1 II) | No + Caduceus, OMKit, db firmware, E-M1 III Mod Builder | Some bodies + Caduceus, db firmware, OM-1 color profiles |
| 12-color editing, live view and movie | No | Some bodies + om10mi-mods (live view), Asclepius (E-PL8, live view) | Some bodies + Caduceus | No + OMKit | Some bodies + Caduceus |
| Longer movie limit | No | No + om10mi-mods, Olympus-EM5ii-Firmware | No + Caduceus, em1x-mod, em12-firmware (E-M1 II), em1ii-final-mod (E-M1 II), Olymging Recipe (E-M1 II) | No + E-M1 III Mod Builder | Yes |
| 10-bit movie | No | No | No | No | Yes |
| Grain and other per-pixel effects | No + EPM2Mod (RAW photos, not released), fovea (E-PL3), Fovea-Film (E-PL3) | No + em10brew, om10mi-mods, Asclepius (E-PL8), Caduceus-EM10II, caduceus-penf, PEN-F tone and grain, Olympus-EM5ii-Firmware, fenykl film recipes (E-M10 II), Olymging Recipe (E-M5 II) | No + Caduceus, Caduceus-EM10IV, Olymging Recipe (E-M1 II) | No + OMKit, Caduceus | Some bodies + Caduceus, db firmware |
| Wide aspect ratios (21:9 or 65:24) | No + EPM2Mod (RAW photos, not released) | No + Caduceus-EM10II | No + Caduceus, Caduceus-EM10IV, Caduceus-EM1X, em1x-mod, em12-firmware (E-M1 II) | No + open-em1m3, E-M1 III Mod Builder | No + Caduceus, OM-1 color profiles |
| Date stamp in the JPEG | No + EPM2Mod (RAW photos, not released), Fovea-Film (E-PL3) | No | No | No | No + Nostalgia-OM, Nostalgia-OM1 |
| Focus stacking with any lens | No | Some bodies + db firmware, em1-fwmod (E-M1), Olympus-EM5ii-Firmware | No + db firmware, em1x-mod, emudojo/caduceus, Olymging Recipe (E-M1 II) | No + db firmware, open-em1m3, E-M1 III Mod Builder | No + db firmware |
| Film simulations | No + EPM2Mod, pen-ep-mods (E-P3), fovea (E-PL3), Fovea-Film (E-PL3) | No + om10mi-mods, Latent (E-M10), Olympus-EM5ii-Firmware, Caduceus-EM10II, fenykl film recipes (E-M10 II), caduceus-penf, E-PL8 film simulation, Asclepius (E-PL8), Olymging Recipe (E-M5 II) | No + Caduceus, Caduceus-EM10IV, Caduceus-EM1X, db firmware, em1x-mod, em12-firmware (E-M1 II), Olymging Recipe (E-M1 II) | No + Caduceus, OMKit, open-em1m3, db firmware | No + Caduceus, Nostalgia-OM, Nostalgia-OM1, db firmware |
| Looks or code from the card | No + EPM2Mod, fovea (E-PL3), Fovea-Film (E-PL3) | No + em10brew, fenykl (E-M10 II), Caduceus-EM10II, caduceus-penf, Olympus-EM5ii-Firmware | No + Caduceus, Caduceus-EM10IV, Caduceus-EM1X, db firmware, em12-firmware (E-M1 II) | No + OMKit, Caduceus, db firmware, open-em1m3 | No + Caduceus, Nostalgia-OM, db firmware |
| Aperture ring (Panasonic lenses) | No + CadOS (E-M5) | No + db firmware, Caduceus-EM10II | No + db firmware, Caduceus-EM1X | No + db firmware | No + db firmware |
| Star tracking | No | No | No | No | No + OM Startrack |
| Start-up with a broken stabilizer (Disable IBIS) | No + EPM2Mod, pen-ep-mods (E-P3) | No | No | No | No |

## Why EPM2Mod is not a fork

EPM2Mod is an independent implementation that draws ideas from other projects. Writing it from scratch was easier than porting because TruePic VI has a different color engine.

## Projects based on Caduceus

[Caduceus](https://github.com/cakelesscoder/caduceus-ep7) is a mod for the E-P7. Other developers have adapted it to these cameras:

- E-M1 Mark II: [emudojo/caduceus](https://github.com/emudojo/caduceus)
- E-M1X: [Caduceus-EM1X](https://github.com/jbierling/Caduceus-EM1X)
- E-M5 Mark II: [Olympus-EM5ii-Firmware](https://github.com/yogihybo/Olympus-EM5ii-Firmware)
- E-M10 Mark II: [Caduceus-EM10II](https://github.com/jbierling/Caduceus-EM10II)
- E-M10 Mark IV: [Caduceus-EM10IV](https://github.com/hessius/Caduceus-EM10IV)
- E-PL9: [caduceus-epl9](https://github.com/JuiceLee999/caduceus-epl9)
- PEN-F: [caduceus-penf](https://github.com/Jezzman12/caduceus-penf)
- OM-3: [caduceus-om3](https://github.com/androidfanman/caduceus-om3)
- OM-5: [tadejs/caduceus-om5](https://github.com/tadejs/caduceus-om5)
- OM-5 Mark II: [xulfr/caduceus-om5](https://github.com/xulfr/caduceus-om5)

## Projects that use EPM2Mod

Other camera projects use parts of EPM2Mod or credit its work:

- [pen-ep-mods](https://github.com/Ilia/pen-ep-mods) turns off a broken stabilizer on the E-P1, E-P2, and E-P3 and adds film simulations. Its E-P1 and E-P2 builds also add focus peaking, zebra, wide crops, and film simulations from the card, and are marked tested on a camera. It [credits EPM2Mod](https://github.com/Ilia/pen-ep-mods#acknowledgements) for the Disable IBIS edits, the film simulation method, the Portra data, and the container format.
- [ep1-no-ibis-mod](https://github.com/MrJoshMurray/ep1-no-ibis-mod) is a Disable IBIS mod for the E-P1 using EPM2Mod's container code.
- [ep1-film-mod](https://github.com/MrJoshMurray/ep1-film-mod) adds film simulations to the E-P1 and also uses EPM2Mod's container code.
- [EPL1Mod](https://github.com/Olypolybius/EPL1Mod) puts ten film simulations in place of the art filters on the E-PL1. Eight of them come from EPM2Mod's film fits. It also adds focus peaking, film grain, more functions for the Fn and record buttons, and a Windows installer. Its build for broken stabilizers is marked tested on two cameras. Its build for working stabilizers is not tested on a camera yet.
- [CadOS](https://github.com/jbierling/CadOS-EM5I) adds focus peaking, white balance from 1000 K, and the aperture ring of Panasonic lenses to the E-M5, and is marked tested on one camera. It [credits EPM2Mod](https://github.com/jbierling/CadOS-EM5I/blob/main/NOTICE) for the firmware file format and for the idea and the drawing loop of its focus peaking.
- [Asclepius](https://github.com/ClockworkIdiot/Asclepius_E-PL8) adds film simulations, 12-color editing, and film grain to the E-PL8, and is marked tested on one camera. It credits EPM2Mod for the method it used to examine the camera's color model.
