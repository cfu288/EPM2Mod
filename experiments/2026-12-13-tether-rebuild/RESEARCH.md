# How working photographers tether: sources (2026-12-13)

This note summarizes what published sources say photographers do when tethering. It is meant for comparison with the owner's own workflow, which has not been documented yet, and it contains no requirements. Because most of these sources come from tool makers (Capture One, Adobe, Tether Tools), their claims about the benefits of tethering are promotional.

## Why they tether

- To check focus and fine detail on a large screen rather than the camera's small display. Product photographers often inspect several points at once using Capture One's multi-loupe ([Tether Tools, product guide][tt-product], [Fstoppers][fs-commercial]).
- To let clients review shots during the shoot. Clients often watch on a second monitor or an iPad that can view images without being able to trigger the camera ([Tether Tools][tt-pov], [Format][format]).
- To rate, star, or color-label images as they arrive, which cuts down on sorting after the shoot ([Two Loves Studio][twoloves], [Tether Tools, food guide][tt-food]).
- Primarily for studio work, including product, still life, food, portrait, and fashion photography ([Fstoppers][fs-studio], [Format][format]).

## What the tools do at each capture

- **Folder per set.** Capture One writes incoming images to a Session's Capture folder; when moving to a new set or look, the photographer chooses a new "Next Capture Location" ([Capture One, sessions][c1-sessions], [Fstoppers][fs-c1session]).
- **Naming.** The tethering software names the files instead of the camera card. Capture One's "Next Capture Naming" builds names from tokens (such as job, SKU, and counter) and resets the counter for each folder ([Capture One support][c1-naming]). Lightroom Classic's tethered capture offers a "Filename - Sequence" option that combines the session name with a counter starting at a chosen number ([Adobe][lr-import]).
- **Adjustments on arrival.** Capture One can apply "Next Capture Adjustments" automatically: defaults, a style, or the settings copied from the previous capture ([Capture One support][c1-adjust], [CreativeLive][cl-adjust]).
- **Live view and overlay.** Capture One provides a Live View window with a focus meter and an overlay so photographers can compose against a layout ([Capture One support][c1-live]).
- **Card or computer.** By default, darktable's tethering (via gphoto2) saves images only to the computer, not to the memory card ([darktable][dt-overview]). Capture One's mobile app defaults to "Capture One + Card" when a card is inserted ([Capture One][c1-live]); no documentation was found for the desktop default.
- **Watched folder.** When an application does not support tethering a given camera, Adobe's documented workaround is to have the camera maker's software save files to a folder monitored by Lightroom Classic's Auto Import. That folder must start out empty, and subfolders are not monitored ([Adobe, auto import][lr-auto]).
- **Command line.** `gphoto2 --capture-tethered` waits for the camera to take a photo and downloads it; a hook script can then process or display each file as it arrives ([gphoto2 man page][gp2-man], [darktable][dt-trouble]).

## Olympus PEN bodies today

- **Lightroom Classic** tethers only the Canon, Fujifilm, Nikon, Sony and Leica models on Adobe's list; for any other
  camera Adobe says to ask its maker [Adobe, tethered camera support][lr-cams].
- **Capture One** staff said there are no immediate plans to tether Olympus cameras [Capture One forum][c1-oly].
- **OM Capture**, the maker's own app, lists OM-1 and E-M1 bodies only; no PEN [OM SYSTEM][omcapture].
- So an E-PM2 owner cannot tether with any of these today. For unsupported cameras the documented route is a
  camera-control program that saves into the folder that Capture One's Hot Folder or Lightroom's watched folder
  imports from, and the editor shows and names the photos. Capture One's support pages describe pointing the other program at the Session's
  Capture folder and enabling the Hot Folder (from a search summary; the page refused a direct fetch, so this is
  not read in full) [Capture One support][c1-hotfolder]; Tether Tools describes
  Smart Shooter saving into a Capture One session's Capture folder for the client to watch [Tether Tools][tt-hot];
  Adobe documents Auto Import for exactly this case [Adobe, auto import][lr-auto].

## What breaks for tethering photographers

- Dropped connections: long or passive cables, charging while tethered, a low battery, camera sleep, macOS scanning the
  card [Capture One, troubleshooting][c1-trouble], [Tether Tools, connectivity guide][tt-conn],
  [Canon forum][canon-cable]. Users report turning the camera off and on restores the link [Adobe forum][lr-forum].
- Another program holding the camera (the maker's app open) [Adobe, troubleshoot tethered capture][lr-trouble].

## Points to compare with the owner's workflow

- Does he rename files himself, or keep the camera's filenames?
- Does he use one folder per shoot, or create a new folder for each set?
- Does he want photos saved to the memory card as well as the computer?
- Which program displays the photos: our own window, Lightroom (via watched folder or tethering), or Capture One?
- Does he trigger the shutter from the camera or from the computer, and does he need live view on the computer?
- Does anyone else (such as a client) view the screen?

[tt-product]: https://tethertools.com/wp-content/uploads/guides/the_product_photographers_guide_to_tethering.pdf
[tt-food]: https://tethertools.com/wp-content/uploads/guides/the_food_photographers_guide_to_tethering.pdf
[tt-pov]: https://tethertools.com/blog/my-pov-on-tethering-for-product-photography/
[fs-commercial]: https://fstoppers.com/bts/why-tethering-essential-part-commercial-photography-225281
[fs-studio]: https://fstoppers.com/studio/why-studio-photographers-love-tethering-636928
[fs-c1session]: https://fstoppers.com/capture-one/how-set-your-capture-one-session-improve-your-tethered-shooting-workflow-250210
[format]: https://www.format.com/magazine/resources/photography/what-is-tethered-photography
[twoloves]: https://twolovesstudio.com/blog/why-tether/
[c1-sessions]: https://www.captureone.com/blog/sessions-101-discussing-the-concept
[c1-naming]: https://support.captureone.com/hc/en-us/articles/360002550337
[c1-adjust]: https://support.captureone.com/hc/en-us/articles/360002556677
[c1-live]: https://support.captureone.com/hc/en-us/categories/25389970598429-Shooting-Tethered
[cl-adjust]: https://site.creativelive.com/class/get-the-most-out-of-your-photos-with-capture-one-pro-12-david-grover/lessons/handling-next-capture-adjustments
[lr-import]: https://helpx.adobe.com/sk/lightroom-classic/desktop/import-photos/photo-video-import-options.html
[lr-auto]: https://helpx.adobe.com/au/lightroom-classic/desktop/import-photos/import-photos-automatically.html
[dt-overview]: https://docs.darktable.org/usermanual/5.8/en/tethering/overview/
[dt-trouble]: https://docs.darktable.org/usermanual/5.8/en/tethering/troubleshooting/
[gp2-man]: https://man.archlinux.org/man/gphoto2.1.en
[lr-cams]: https://helpx.adobe.com/au/lightroom-classic/desktop/kb/tethered-camera-support.html
[c1-oly]: https://support.captureone.com/hc/en-us/community/posts/360014432637-Thetering-with-Olympus
[omcapture]: https://software.omsystem.com/omcapture/en/
[tt-hot]: https://tethertools.com/blog/tech-tip-using-watched-and-hot-folders-for-tethered-photography/
[c1-trouble]: https://support.captureone.com/hc/en-us/articles/360002727817
[tt-conn]: https://tethertools.com/wp-content/uploads/2024/08/TT-ConnectivityTroubleshootingGuide_2024_08.pdf
[canon-cable]: https://community.usa.canon.com/t5/Professional-Video/R5-C-flaky-connection-with-15ft-tethering-cable/td-p/386005
[lr-forum]: https://community.adobe.com/t5/lightroom-classic-discussions/tethered-shooting-in-lr5/m-p/5223751/highlight/true
[lr-trouble]: https://helpx.adobe.com/lightroom/kb/troubleshoot-tethered-capture-lightroom.html
[c1-hotfolder]: https://support.captureone.com/hc/en-us/articles/360002562437
