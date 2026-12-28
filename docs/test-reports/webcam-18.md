# Test report: webcam-18

This report says how EPM2Mod 2027.03.11 was tested. The emulator runs the camera's firmware on a computer, without the camera's parts. The emulator tests ran the Disable IBIS file. The camera tests ran on a real E-PM2.

**All 154 tests that a release needs passed.**

| Firmware file | Ran on a camera | sha256 |
|---|---|---|
| Standard | no | `06f2dd0ca59a9d16008fd90fc61b14382e633f40eee9e011610defdaf6d9b395` |
| Disable IBIS | yes | `241c3aac3cb2c19e5a00eb99e8f439c2e24bcc806306440f960f4328538577b5` |

A release shows its own date on the Firmware screen, so its files have another sha256.

## What was tested

### Card over USB

| Test | Emulator | Camera |
|---|---|---|
| A look pack that my computer sends in parts is on the card byte for byte. | passed, 2026-12-28 |  |
| A new look pack replaces the one on the card. | passed, 2026-12-28 |  |
| The camera writes no file that it does not know. | passed, 2026-12-28 |  |
| The camera does not remove a photo for the computer. | passed, 2026-12-28 |  |
| After a file that the camera refused, my card is as it was. | passed, 2026-12-28 |  |
| My computer puts a file on the card through the camera, byte for byte. |  | passed, 2026-12-28 |
| My computer takes that file off the card again, and no other. |  | passed, 2026-12-28 |

### Debug Log

| Test | Emulator | Camera |
|---|---|---|
| With Debug Log On, the camera writes EPM2LOG.BIN to the card. | passed, 2026-12-28 |  |
| With Debug Log Off, the camera writes no log to the card. | passed, 2026-12-28 |  |
| With no card in the camera, Debug Log On leaves the camera working. | passed, 2026-12-28 |  |

### Disable IBIS

| Test | Emulator | Camera |
|---|---|---|
| With Disable IBIS, Image Stabilizer is gray in the menu. | passed, 2026-12-28 |  |

### Film simulations

| Test | Emulator | Camera |
|---|---|---|
| Load Looks puts the film simulations of my look pack in the ART menu. | passed, 2026-12-28 |  |
| The film simulations are still there when I start the camera without the card. | passed, 2026-12-28 |  |
| Without a look pack, Load Looks changes no film simulation. | passed, 2026-12-28 |  |
| With a damaged look pack, Load Looks changes no film simulation. | passed, 2026-12-28 |  |
| Each JPEG of an ART BKT shot has the name of its film simulation. |  | passed, 2026-12-28 |
| A film simulation in ART 6, Pin Hole's place, has the same white balance as in another place. |  | passed, 2026-12-28 |

### Focus peaking

| Test | Emulator | Camera |
|---|---|---|
| In MF, live view has the peaking lines in the color I chose. | passed, 2026-12-28 |  |
| The lines are there again after I open and close a menu. | passed, 2026-12-28 |  |
| With autofocus, live view has no lines. | passed, 2026-12-28 |  |
| With Peaking Off, live view has no lines in MF. | passed, 2026-12-28 |  |
| In MF the camera draws the peaking lines on real live view all the time. |  | passed, 2026-12-28 |
| While the lines are on, the Debug Log does not fill with the same record. |  | passed, 2026-12-28 |

### Interval shooting

| Test | Emulator | Camera |
|---|---|---|
| With Time Lapse Settings On, the camera waits for the shutter button. | passed, 2026-12-28 |  |
| Time Lapse Settings Off brings back what On had changed, such as the drive mode. | passed, 2026-12-28 |  |
| A change to iAUTO ends the wait. | passed, 2026-12-28 |  |
| Time Lapse Settings cannot be set in iAUTO, ART, SCN and movie mode. | passed, 2026-12-28 |  |
| Time Lapse Settings cannot be set while the camera's clock is not set. | passed, 2026-12-28 |  |
| With Time Lapse Settings On and the clock lost, the camera starts in my shooting mode. | passed, 2026-12-28 |  |
| With Time Lapse Settings On and the clock lost, the camera starts in S when S is my shooting mode. | passed, 2026-12-28 |  |
| When the power goes while the camera waits and the clock is lost, it starts in my shooting mode, and the row is Off. | passed, 2026-12-28 |  |
| When the power goes while the camera waits and the clock is set, it starts in my shooting mode with the row On. | passed, 2026-12-28 |  |
| I set 3 frames, press the shutter button once, and get 3 photos. |  | passed, 2026-12-28 |
| The photos of a sequence are at least my interval of 1 s apart. |  | passed, 2026-12-28 |

### Level gauge

| Test | Emulator | Camera |
|---|---|---|
| With its row On, INFO reaches the Level Gauge in live view. | passed, 2026-12-28 |  |
| With its row Off, INFO does not show the Level Gauge. | passed, 2026-12-28 |  |
| The Level Gauge follows the camera's own tilt sensor. |  | passed, 2026-12-28 |

### Light Box

| Test | Emulator | Camera |
|---|---|---|
| With its row On, INFO in playback reaches the Light Box. | passed, 2026-12-28 |  |
| With its row Off, INFO in playback does not show the Light Box. | passed, 2026-12-28 |  |
| The Light Box shows two of my photos side by side. |  | passed, 2026-12-28 |

### Lowest shutter speed

| Test | Emulator | Camera |
|---|---|---|
| The row Lowest S/S Setting keeps the shutter speed that I choose. | passed, 2026-12-28 |  |
| In P the shutter speed stays at my limit, and the ISO rises instead. | passed, 2026-12-28 |  |
| In A the shutter speed stays at my limit, and the ISO rises instead. | passed, 2026-12-28 |  |
| With the row on Auto, the shutter speed goes as low as Olympus's own. | passed, 2026-12-28 |  |
| With an ISO that I set myself, the limit does nothing. | passed, 2026-12-28 |  |
| With a limit faster than the light allows, my photo has that shutter speed at a higher ISO. |  | passed, 2026-12-28 |

### Mysets

| Test | Emulator | Camera |
|---|---|---|
| Fn loads the Myset I chose, and Fn again brings my settings back. | passed, 2026-12-28 |  |
| The movie button loads the Myset I chose, and pressing it again brings my settings back. | passed, 2026-12-28 |  |
| Reset/Myset, Set saves my settings and my shooting mode in the Myset. | passed, 2026-12-28 |  |
| A Myset that I choose on the mode screen loads with what I saved in it, its shooting mode included. | passed, 2026-12-28 |  |
| MENU, OK leaves the Myset and brings my settings back. | passed, 2026-12-28 |  |
| Fn leaves a Myset that I chose on the mode screen, and brings my settings back. | passed, 2026-12-28 |  |
| A tap on a Myset's row of the mode screen loads that Myset. | passed, 2026-12-28 |  |
| The mode screen offers only the Mysets that I saved. | passed, 2026-12-28 |  |
| With no Myset saved, iAUTO is in its place on the mode screen. | passed, 2026-12-28 |  |
| A Myset keeps the rows that EPM2Mod adds, such as Peaking and Lowest S/S Setting. | passed, 2026-12-28 |  |
| What I change while a Myset is on is gone the next time I load it. | passed, 2026-12-28 |  |
| With Mysets for iAUTO Off, giving Fn another function leaves the Myset. | passed, 2026-12-28 |  |
| Giving Fn another function keeps the Myset on while the movie button still has it, and that button leaves it. | passed, 2026-12-28 |  |
| When I switch the camera off and on, the Myset is still on, and Fn leaves it. | passed, 2026-12-28 |  |
| Fn does nothing when its Myset was never saved. | passed, 2026-12-28 |  |
| Fn on a Myset does nothing in movie mode. | passed, 2026-12-28 |  |
| While the movie button's Myset is on, Fn does not load its own. | passed, 2026-12-28 |  |
| Fn on a Myset does nothing while interval shooting waits for the shutter button. | passed, 2026-12-28 |  |
| Fn on a Myset does nothing while the menu is open. | passed, 2026-12-28 |  |
| Fn does nothing while the camera writes a photo or a computer copies a file, and works after that. | passed, 2026-12-28 |  |
| Reset, Basic with a Myset on by Fn leaves the Myset and gives the default settings. | passed, 2026-12-28 |  |
| Reset, Basic with a Myset on by the movie button leaves the Myset and gives the default settings. | passed, 2026-12-28 |  |
| Reset, Basic with a Myset on by the mode screen leaves the Myset and gives the default settings. | passed, 2026-12-28 |  |
| A photo that I take with a Myset on has the film simulation and the exposure that I saved in it. |  | passed, 2026-12-28 |

### ART BKT in RAW Data Edit

| Test | Emulator | Camera |
|---|---|---|
| ART BKT turns one RAW into a JPEG in my Picture Mode and one for each film simulation that is On. | passed, 2026-12-28 |  |
| With no film simulation On, ART BKT makes the one JPEG in my Picture Mode. | passed, 2026-12-28 |  |
| Each JPEG of ART BKT has the name of its film simulation. |  | passed, 2026-12-28 |
| A RAW that I develop with Custom1 becomes a JPEG with the name of Custom1's film simulation. |  | passed, 2026-12-28 |

### Run Custom Script

| Test | Emulator | Camera |
|---|---|---|
| Run Custom Script runs the script on my card. | passed, 2026-12-28 |  |
| After the script, the camera shows its Firmware row and keeps my shooting mode. | passed, 2026-12-28 |  |
| In every shooting mode but movie, the camera shows its Firmware row after the script and keeps the mode. | passed, 2026-12-28 |  |
| With a Myset on, the camera shows its Firmware row after the script, and the Myset stays on. | passed, 2026-12-28 |  |
| With no script on the card, the camera shows its Firmware row and keeps my shooting mode. | passed, 2026-12-28 |  |
| After a script that ends in movie mode, the camera shows its Firmware row and stays in movie mode. | passed, 2026-12-28 |  |
| After a script that ends in playback, the camera shows its Firmware row and keeps my shooting mode. | passed, 2026-12-28 |  |
| A script that the computer did not check for this firmware does not run. | passed, 2026-12-28 |  |
| With no script on the card, the camera works on. | passed, 2026-12-28 |  |

### Screen over USB

| Test | Emulator | Camera |
|---|---|---|
| Plugged in with no session, the firmware switches the screen off after the Backlit LCD time. | passed, 2026-12-28 |  |
| A key lights the dark screen, whether I press it or the computer does. | passed, 2026-12-28 |  |
| A webcam session keeps the screen dark, also when it was dark before. | passed, 2026-12-28 |  |
| The end of a webcam session lights the screen. | passed, 2026-12-28 |  |
| In a webcam session a key lights the screen for the Backlit LCD time, at most for a minute. | passed, 2026-12-28 |  |
| The key with which the computer starts the recording does not light the screen. | passed, 2026-12-28 |  |
| After a key, the end of the webcam session leaves the screen lit. | passed, 2026-12-28 |  |
| While I tether, the screen follows the Backlit LCD time and my keys, as in normal use. | passed, 2026-12-28 |  |
| When tethering starts, the computer lights the dark screen. | passed, 2026-12-28 |  |
| When the computer lights the screen in a webcam session, it goes dark again after the Backlit LCD time. | passed, 2026-12-28 |  |
| A webcam session after tethering is dark, and tethering after it is lit. | passed, 2026-12-28 |  |
| When I pull the cable while the screen is dark, it lights. | passed, 2026-12-28 |  |
| From the first step of a firmware update to its end, the screen is lit. | passed, 2026-12-28 |  |
| When the camera cannot start the screen's task at once, it starts it with the next key. | passed, 2026-12-28 |  |
| When the camera uses that task for something else, the screen stays as Olympus has it. | passed, 2026-12-28 |  |
| In USB mode Storage, the screen is as Olympus has it. | passed, 2026-12-28 |  |
| With Backlit LCD on Hold and no session, the screen stays lit. | passed, 2026-12-28 |  |
| In none of these orders does the camera freeze. | passed, 2026-12-28 |  |
| Plugged in, my camera's screen goes dark after my Backlit LCD time. |  | passed, 2026-12-28 |
| A button press lights the dark screen. |  | passed, 2026-12-28 |
| The backlight itself is on and off when the firmware says so. |  | passed, 2026-12-28 |
| When I start to tether, the dark screen lights, and it goes dark after my Backlit LCD time. |  | passed, 2026-12-28 |
| While I tether, a button press lights the dark screen. |  | passed, 2026-12-28 |
| While I tether, the backlight itself is on and off when the firmware says so. |  | passed, 2026-12-28 |
| While the webcam streams, the screen is dark, also after a photo, and a press lights it for my Backlit LCD time only. |  | passed, 2026-12-28 |
| While the webcam streams, the backlight itself is off. |  | passed, 2026-12-28 |
| While the webcam streams, the camera does not start its own Backlit LCD time. |  | passed, 2026-12-28 |

### Snap focus

| Test | Emulator | Camera |
|---|---|---|
| Fn sends the lens to my Preset MF distance. | passed, 2026-12-28 |  |
| Fn switches the camera to manual focus. | passed, 2026-12-28 |  |
| Fn again brings my AF mode back. | passed, 2026-12-28 |  |
| When I was in MF already, Fn again goes to autofocus, as Olympus's own MF function does. | passed, 2026-12-28 |  |
| Preset MF does nothing in movie mode. | passed, 2026-12-28 |  |
| Fn does nothing while interval shooting waits, as Olympus's own MF function, so my AF mode stays. | passed, 2026-12-28 |  |
| When I switch the camera off and on, Preset MF is on again, and Fn brings my AF mode back. | passed, 2026-12-28 |  |
| When I load a Myset and leave it, Preset MF is on again, and Fn brings my AF mode back. | passed, 2026-12-28 |  |
| When I change to SCN and back, Preset MF is on again, and Fn brings my AF mode back. | passed, 2026-12-28 |  |
| When I load a Myset in the moment that the lens reaches my distance, Preset MF is on again after the Myset. | passed, 2026-12-28 |  |
| When I load a Myset and leave it at once, Preset MF is on again, also when the camera loads the settings slowly. | passed, 2026-12-28 |  |
| When I load a Myset, change to SCN or switch the camera off while the lens still moves, Preset MF is on again after it. | passed, 2026-12-28 |  |
| When I switch the camera on and change the mode before the lens answers, Preset MF is on after it, with the lens. | passed, 2026-12-28 |  |
| When I change from P to A and back, Preset MF is off, and my AF mode is back. | passed, 2026-12-28 |  |
| When I change to movie mode and back, Preset MF is off, and my AF mode is back. | passed, 2026-12-28 |  |
| When I was in MF before the press, Preset MF is still on after movie mode, with the lens at my distance. | passed, 2026-12-28 |  |
| In my own MF, no start, Myset or mode change moves the lens or switches Preset MF on. | passed, 2026-12-28 |  |
| When I switch the camera on without a lens, it stays in MF without an error. With the lens, Preset MF is on. | passed, 2026-12-28 |  |
| Fn moves my real lens to 2 m. |  | passed, 2026-12-28 |

### Spot metering

| Test | Emulator | Camera |
|---|---|---|
| With its row On, Spot meters at my AF target. | passed, 2026-12-28 |  |
| With its row On, Spot Hilight meters at my AF target. | passed, 2026-12-28 |  |
| With its row On, Spot Shadow meters at my AF target. | passed, 2026-12-28 |  |
| With its row Off, Spot meters in the center, as Olympus's own. | passed, 2026-12-28 |  |
| With All Targets, Spot meters in the center. | passed, 2026-12-28 |  |
| The row Spot of Spot Metering keeps On. | passed, 2026-12-28 |  |
| The row Spot Metering is gray in iAUTO, SCN and movie mode, as Olympus's own Metering row. | passed, 2026-12-28 |  |
| With Spot On, the exposure of my photo follows the AF target. |  | passed, 2026-12-28 |

### USB update

| Test | Emulator | Camera |
|---|---|---|
| The camera lights its screen before it writes the new firmware. | passed, 2026-12-28 |  |
| The camera refuses to write a firmware that it did not check. | passed, 2026-12-28 |  |

### Webcam

| Test | Emulator | Camera |
|---|---|---|
| No other part of the firmware writes where the camera keeps its list of frames. | passed, 2026-12-28 |  |
| My Mac shows the camera in Full HD at 30 frames a second. |  | passed, 2026-12-28 |
| The picture never stands still for more than half a second. |  | passed, 2026-12-28 |
| The Mac has each picture at once: half of them within 50 ms. |  | passed, 2026-12-28 |
| The webcam writes nothing to my card. |  | passed, 2026-12-28 |
| When I stop the webcam, the camera ends its recording and says so. |  | passed, 2026-12-28 |
| The Mac gets each frame once and whole, by the camera's own list of frames. |  | passed, 2026-12-28 |
| The webcam starts on a camera that I switched on with another function, such as Magnify, on my movie button, and the button magnifies after it, with the cable still in. |  | passed, 2026-12-28 |
| The webcam starts when my movie quality is Motion JPEG. |  | passed, 2026-12-28 |
| A photo that I take from the Mac during the stream lands in my folder, whole and once. |  | passed, 2026-12-28 |
| After a photo, the webcam's picture comes back. |  | passed, 2026-12-28 |
| When the camera goes off in the middle of the stream and comes back, the picture comes back by itself. |  | passed, 2026-12-28 |
| A movie that I record with the movie button, with the cable in, is saved whole on the card (the test itself gives the button this function). |  | passed, 2026-12-28 |

### Camera restore

| Test | Emulator | Camera |
|---|---|---|
| After a test session my camera has my settings, my shooting mode and my card again. |  | passed, 2026-12-28 |

### Tethering

| Test | Emulator | Camera |
|---|---|---|
| Each photo that I take with the shutter button lands in my folder on the Mac, whole and once. |  | passed, 2026-12-28 |

## What was not tested

- **USB update**, needs a person: I update the camera over USB with its screen lit, and then it runs the new version.
- **Debug Log** has no test of its own on a camera.
- **Disable IBIS** has no test of its own on a camera.
- **Run Custom Script** has no test of its own on a camera.

The tests also have these limits:

- When a photo of a test fails and exactly one other photo is new, the suite takes that one for the test's. It keeps a copy
  and names the photo.
- When the first card was empty, or the new card has all of its file names, the suite does not see that the card changed.
- The webcam cases start a command of their own. The suite doesn't check which camera that command opens.
- Two sessions at the same time can remove each other's saved state. Run one session at a time.
- A build's label doesn't identify its image. A result counts for the sha256 that you give with `--sha256`, so check it
  against the camera log.
