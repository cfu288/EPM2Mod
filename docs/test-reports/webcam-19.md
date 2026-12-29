# Test report: webcam-19

This report says how EPM2Mod 2027.03.12 was tested. The emulator runs the camera's firmware on a computer, without the camera's parts. The camera tests ran on a real E-PM2.

**All 156 tests that a release needs passed.**

| Firmware file | Passed in the emulator | Passed on a camera | sha256 |
|---|---|---|---|
| Standard | 116 | 38 | `3e3cace66dc64ccf1a2d32322f492d6f3fa18545da5a08fd76806287bd063703` |
| Disable IBIS | 117 | not run | `b692b7e9a2d8b7fc6d8e7f1998f5cfdb5fdbd6189970d1c2a5646215b2adfe1d` |

The Disable IBIS test applies only to the Disable IBIS file. A release shows its own date on the Firmware screen, so its files have another sha256.

## Features

Each test runs where it can show a result. The emulator tests menus, buttons, settings and shooting modes. The camera tests what needs real parts, such as photos, the lens and video.

| Feature | Passed in the emulator | Passed on a camera |
|---|---|---|
| Card over USB | 5 of 5 | 2 of 2 |
| Debug Log | 3 of 3 | tested in the emulator |
| Disable IBIS | 1 of 1 | tested in the emulator |
| Film simulations | 4 of 4 | 2 of 2 |
| Focus peaking | 4 of 4 | 2 of 2 |
| Interval shooting | 9 of 9 | 2 of 2 |
| Level gauge | 2 of 2 | 1 of 1 |
| Light Box | 2 of 2 | 1 of 1 |
| Lowest shutter speed | 5 of 5 | 1 of 1 |
| Mysets | 23 of 23 | 1 of 1 |
| ART BKT in RAW Data Edit | 2 of 2 | 2 of 2 |
| Run Custom Script | 9 of 9 | tested in the emulator |
| Screen over USB | 18 of 18 | 9 of 9 |
| Snap focus | 18 of 18 | 1 of 1 |
| Spot metering | 7 of 7 | 1 of 1 |
| Tethering | 2 of 2 | 1 of 1 |
| USB update | 2 of 2 | tested in the emulator |
| Webcam | 1 of 1 | 12 of 12 |
| Camera restore | tested on a camera | 1 of 1 |

## What was tested

### Card over USB

| Test | Where | Result |
|---|---|---|
| A look pack that my computer sends in parts is on the card byte for byte. | Emulator | passed, 2026-12-29 |
| A new look pack replaces the one on the card. | Emulator | passed, 2026-12-29 |
| The camera writes no file that it does not know. | Emulator | passed, 2026-12-29 |
| The camera does not remove a photo for the computer. | Emulator | passed, 2026-12-29 |
| After a file that the camera refused, my card is as it was. | Emulator | passed, 2026-12-29 |
| My computer puts a file on the card through the camera, byte for byte. | Camera | passed, 2026-12-29 |
| My computer takes that file off the card again, and no other. | Camera | passed, 2026-12-29 |

### Debug Log

| Test | Where | Result |
|---|---|---|
| With Debug Log On, the camera writes EPM2LOG.BIN to the card. | Emulator | passed, 2026-12-29 |
| With Debug Log Off, the camera writes no log to the card. | Emulator | passed, 2026-12-29 |
| With no card in the camera, Debug Log On leaves the camera working. | Emulator | passed, 2026-12-29 |

### Disable IBIS

| Test | Where | Result |
|---|---|---|
| With Disable IBIS, Image Stabilizer is gray in the menu. | Emulator | passed, 2026-12-29 |

### Film simulations

| Test | Where | Result |
|---|---|---|
| Load Looks puts the film simulations of my look pack in the ART menu. | Emulator | passed, 2026-12-29 |
| The film simulations are still there when I start the camera without the card. | Emulator | passed, 2026-12-29 |
| Without a look pack, Load Looks changes no film simulation. | Emulator | passed, 2026-12-29 |
| With a damaged look pack, Load Looks changes no film simulation. | Emulator | passed, 2026-12-29 |
| Each JPEG of an ART BKT shot has the name of its film simulation. | Camera | passed, 2026-12-29 |
| A film simulation in ART 6, Pin Hole's place, has the same white balance as in another place. | Camera | passed, 2026-12-29 |

### Focus peaking

| Test | Where | Result |
|---|---|---|
| In MF, live view has the peaking lines in the color I chose. | Emulator | passed, 2026-12-29 |
| The lines are there again after I open and close a menu. | Emulator | passed, 2026-12-29 |
| With autofocus, live view has no lines. | Emulator | passed, 2026-12-29 |
| With Peaking Off, live view has no lines in MF. | Emulator | passed, 2026-12-29 |
| In MF the camera draws the peaking lines on real live view all the time. | Camera | passed, 2026-12-29 |
| While the lines are on, the Debug Log does not fill with the same record. | Camera | passed, 2026-12-29 |

### Interval shooting

| Test | Where | Result |
|---|---|---|
| With Time Lapse Settings On, the camera waits for the shutter button. | Emulator | passed, 2026-12-29 |
| Time Lapse Settings Off brings back what On had changed, such as the drive mode. | Emulator | passed, 2026-12-29 |
| A change to iAUTO ends the wait. | Emulator | passed, 2026-12-29 |
| Time Lapse Settings cannot be set in iAUTO, ART, SCN and movie mode. | Emulator | passed, 2026-12-29 |
| Time Lapse Settings cannot be set while the camera's clock is not set. | Emulator | passed, 2026-12-29 |
| With Time Lapse Settings On and the clock lost, the camera starts in my shooting mode. | Emulator | passed, 2026-12-29 |
| With Time Lapse Settings On and the clock lost, the camera starts in S when S is my shooting mode. | Emulator | passed, 2026-12-29 |
| When the power goes while the camera waits and the clock is lost, it starts in my shooting mode, and the row is Off. | Emulator | passed, 2026-12-29 |
| When the power goes while the camera waits and the clock is set, it starts in my shooting mode with the row On. | Emulator | passed, 2026-12-29 |
| I set 3 frames, press the shutter button once, and get 3 photos. | Camera | passed, 2026-12-29 |
| The photos of a sequence are at least my interval of 1 s apart. | Camera | passed, 2026-12-29 |

### Level gauge

| Test | Where | Result |
|---|---|---|
| With its row On, INFO reaches the Level Gauge in live view. | Emulator | passed, 2026-12-29 |
| With its row Off, INFO does not show the Level Gauge. | Emulator | passed, 2026-12-29 |
| The Level Gauge follows the camera's own tilt sensor. | Camera | passed, 2026-12-29 |

### Light Box

| Test | Where | Result |
|---|---|---|
| With its row On, INFO in playback reaches the Light Box. | Emulator | passed, 2026-12-29 |
| With its row Off, INFO in playback does not show the Light Box. | Emulator | passed, 2026-12-29 |
| The Light Box shows two of my photos side by side. | Camera | passed, 2026-12-29 |

### Lowest shutter speed

| Test | Where | Result |
|---|---|---|
| The row Lowest S/S Setting keeps the shutter speed that I choose. | Emulator | passed, 2026-12-29 |
| In P the shutter speed stays at my limit, and the ISO rises instead. | Emulator | passed, 2026-12-29 |
| In A the shutter speed stays at my limit, and the ISO rises instead. | Emulator | passed, 2026-12-29 |
| With the row on Auto, the shutter speed goes as low as Olympus's own. | Emulator | passed, 2026-12-29 |
| With an ISO that I set myself, the limit does nothing. | Emulator | passed, 2026-12-29 |
| With a limit faster than the light allows, my photo has that shutter speed at a higher ISO. | Camera | passed, 2026-12-29 |

### Mysets

| Test | Where | Result |
|---|---|---|
| Fn loads the Myset I chose, and Fn again brings my settings back. | Emulator | passed, 2026-12-29 |
| The movie button loads the Myset I chose, and pressing it again brings my settings back. | Emulator | passed, 2026-12-29 |
| Reset/Myset, Set saves my settings and my shooting mode in the Myset. | Emulator | passed, 2026-12-29 |
| A Myset that I choose on the mode screen loads with what I saved in it, its shooting mode included. | Emulator | passed, 2026-12-29 |
| MENU, OK leaves the Myset and brings my settings back. | Emulator | passed, 2026-12-29 |
| Fn leaves a Myset that I chose on the mode screen, and brings my settings back. | Emulator | passed, 2026-12-29 |
| A tap on a Myset's row of the mode screen loads that Myset. | Emulator | passed, 2026-12-29 |
| The mode screen offers only the Mysets that I saved. | Emulator | passed, 2026-12-29 |
| With no Myset saved, iAUTO is in its place on the mode screen. | Emulator | passed, 2026-12-29 |
| A Myset keeps the rows that EPM2Mod adds, such as Peaking and Lowest S/S Setting. | Emulator | passed, 2026-12-29 |
| What I change while a Myset is on is gone the next time I load it. | Emulator | passed, 2026-12-29 |
| With Mysets for iAUTO Off, giving Fn another function leaves the Myset. | Emulator | passed, 2026-12-29 |
| Giving Fn another function keeps the Myset on while the movie button still has it, and that button leaves it. | Emulator | passed, 2026-12-29 |
| When I switch the camera off and on, the Myset is still on, and Fn leaves it. | Emulator | passed, 2026-12-29 |
| Fn does nothing when its Myset was never saved. | Emulator | passed, 2026-12-29 |
| Fn on a Myset does nothing in movie mode. | Emulator | passed, 2026-12-29 |
| While the movie button's Myset is on, Fn does not load its own. | Emulator | passed, 2026-12-29 |
| Fn on a Myset does nothing while interval shooting waits for the shutter button. | Emulator | passed, 2026-12-29 |
| Fn on a Myset does nothing while the menu is open. | Emulator | passed, 2026-12-29 |
| Fn does nothing while the camera writes a photo or a computer copies a file, and works after that. | Emulator | passed, 2026-12-29 |
| Reset, Basic with a Myset on by Fn leaves the Myset and gives the default settings. | Emulator | passed, 2026-12-29 |
| Reset, Basic with a Myset on by the movie button leaves the Myset and gives the default settings. | Emulator | passed, 2026-12-29 |
| Reset, Basic with a Myset on by the mode screen leaves the Myset and gives the default settings. | Emulator | passed, 2026-12-29 |
| A photo that I take with a Myset on has the film simulation and the exposure that I saved in it. | Camera | passed, 2026-12-29 |

### ART BKT in RAW Data Edit

| Test | Where | Result |
|---|---|---|
| ART BKT turns one RAW into a JPEG in my Picture Mode and one for each film simulation that is On. | Emulator | passed, 2026-12-29 |
| With no film simulation On, ART BKT makes the one JPEG in my Picture Mode. | Emulator | passed, 2026-12-29 |
| Each JPEG of ART BKT has the name of its film simulation. | Camera | passed, 2026-12-29 |
| A RAW that I develop with Custom1 becomes a JPEG with the name of Custom1's film simulation. | Camera | passed, 2026-12-29 |

### Run Custom Script

| Test | Where | Result |
|---|---|---|
| Run Custom Script runs the script on my card. | Emulator | passed, 2026-12-29 |
| After the script, the camera shows its Firmware row and keeps my shooting mode. | Emulator | passed, 2026-12-29 |
| In every shooting mode but movie, the camera shows its Firmware row after the script and keeps the mode. | Emulator | passed, 2026-12-29 |
| With a Myset on, the camera shows its Firmware row after the script, and the Myset stays on. | Emulator | passed, 2026-12-29 |
| With no script on the card, the camera shows its Firmware row and keeps my shooting mode. | Emulator | passed, 2026-12-29 |
| After a script that ends in movie mode, the camera shows its Firmware row and stays in movie mode. | Emulator | passed, 2026-12-29 |
| After a script that ends in playback, the camera shows its Firmware row and keeps my shooting mode. | Emulator | passed, 2026-12-29 |
| A script that the computer did not check for this firmware does not run. | Emulator | passed, 2026-12-29 |
| With no script on the card, the camera works on. | Emulator | passed, 2026-12-29 |

### Screen over USB

| Test | Where | Result |
|---|---|---|
| Plugged in with no session, the firmware switches the screen off after the Backlit LCD time. | Emulator | passed, 2026-12-29 |
| A key lights the dark screen, whether I press it or the computer does. | Emulator | passed, 2026-12-29 |
| A webcam session keeps the screen dark, also when it was dark before. | Emulator | passed, 2026-12-29 |
| The end of a webcam session lights the screen. | Emulator | passed, 2026-12-29 |
| In a webcam session a key lights the screen for the Backlit LCD time, at most for a minute. | Emulator | passed, 2026-12-29 |
| The key with which the computer starts the recording does not light the screen. | Emulator | passed, 2026-12-29 |
| After a key, the end of the webcam session leaves the screen lit. | Emulator | passed, 2026-12-29 |
| While I tether, the screen follows the Backlit LCD time and my keys, as in normal use. | Emulator | passed, 2026-12-29 |
| When tethering starts, the computer lights the dark screen. | Emulator | passed, 2026-12-29 |
| When the computer lights the screen in a webcam session, it goes dark again after the Backlit LCD time. | Emulator | passed, 2026-12-29 |
| A webcam session after tethering is dark, and tethering after it is lit. | Emulator | passed, 2026-12-29 |
| When I pull the cable while the screen is dark, it lights. | Emulator | passed, 2026-12-29 |
| From the first step of a firmware update to its end, the screen is lit. | Emulator | passed, 2026-12-29 |
| When the camera cannot start the screen's task at once, it starts it with the next key. | Emulator | passed, 2026-12-29 |
| When the camera uses that task for something else, the screen stays as Olympus has it. | Emulator | passed, 2026-12-29 |
| In USB mode Storage, the screen is as Olympus has it. | Emulator | passed, 2026-12-29 |
| With Backlit LCD on Hold and no session, the screen stays lit. | Emulator | passed, 2026-12-29 |
| In none of these orders does the camera freeze. | Emulator | passed, 2026-12-29 |
| Plugged in, my camera's screen goes dark after my Backlit LCD time. | Camera | passed, 2026-12-29 |
| A button press lights the dark screen. | Camera | passed, 2026-12-29 |
| The backlight itself is on and off when the firmware says so. | Camera | passed, 2026-12-29 |
| When I start to tether, the dark screen lights, and it goes dark after my Backlit LCD time. | Camera | passed, 2026-12-29 |
| While I tether, a button press lights the dark screen. | Camera | passed, 2026-12-29 |
| While I tether, the backlight itself is on and off when the firmware says so. | Camera | passed, 2026-12-29 |
| While the webcam streams, the screen is dark, also after a photo, and a press lights it for my Backlit LCD time only. | Camera | passed, 2026-12-29 |
| While the webcam streams, the backlight itself is off. | Camera | passed, 2026-12-29 |
| While the webcam streams, the camera does not start its own Backlit LCD time. | Camera | passed, 2026-12-29 |

### Snap focus

| Test | Where | Result |
|---|---|---|
| Fn sends the lens to my Preset MF distance. | Emulator | passed, 2026-12-29 |
| Fn switches the camera to manual focus. | Emulator | passed, 2026-12-29 |
| Fn again brings my AF mode back. | Emulator | passed, 2026-12-29 |
| When I was in MF already, Fn again goes to autofocus, as Olympus's own MF function does. | Emulator | passed, 2026-12-29 |
| Preset MF does nothing in movie mode. | Emulator | passed, 2026-12-29 |
| Fn does nothing while interval shooting waits, as Olympus's own MF function, so my AF mode stays. | Emulator | passed, 2026-12-29 |
| When I switch the camera off and on, Preset MF is on again, and Fn brings my AF mode back. | Emulator | passed, 2026-12-29 |
| When I load a Myset and leave it, Preset MF is on again, and Fn brings my AF mode back. | Emulator | passed, 2026-12-29 |
| When I change to SCN and back, Preset MF is on again, and Fn brings my AF mode back. | Emulator | passed, 2026-12-29 |
| When I load a Myset in the moment that the lens reaches my distance, Preset MF is on again after the Myset. | Emulator | passed, 2026-12-29 |
| When I load a Myset and leave it at once, Preset MF is on again, also when the camera loads the settings slowly. | Emulator | passed, 2026-12-29 |
| When I load a Myset, change to SCN or switch the camera off while the lens still moves, Preset MF is on again after it. | Emulator | passed, 2026-12-29 |
| When I switch the camera on and change the mode before the lens answers, Preset MF is on after it, with the lens. | Emulator | passed, 2026-12-29 |
| When I change from P to A and back, Preset MF is off, and my AF mode is back. | Emulator | passed, 2026-12-29 |
| When I change to movie mode and back, Preset MF is off, and my AF mode is back. | Emulator | passed, 2026-12-29 |
| When I was in MF before the press, Preset MF is still on after movie mode, with the lens at my distance. | Emulator | passed, 2026-12-29 |
| In my own MF, no start, Myset or mode change moves the lens or switches Preset MF on. | Emulator | passed, 2026-12-29 |
| When I switch the camera on without a lens, it stays in MF without an error. With the lens, Preset MF is on. | Emulator | passed, 2026-12-29 |
| Fn moves my real lens to 2 m. | Camera | passed, 2026-12-29 |

### Spot metering

| Test | Where | Result |
|---|---|---|
| With its row On, Spot meters at my AF target. | Emulator | passed, 2026-12-29 |
| With its row On, Spot Hilight meters at my AF target. | Emulator | passed, 2026-12-29 |
| With its row On, Spot Shadow meters at my AF target. | Emulator | passed, 2026-12-29 |
| With its row Off, Spot meters in the center, as Olympus's own. | Emulator | passed, 2026-12-29 |
| With All Targets, Spot meters in the center. | Emulator | passed, 2026-12-29 |
| The row Spot of Spot Metering keeps On. | Emulator | passed, 2026-12-29 |
| The row Spot Metering is gray in iAUTO, SCN and movie mode, as Olympus's own Metering row. | Emulator | passed, 2026-12-29 |
| With Spot On, the exposure of my photo follows the AF target. | Camera | passed, 2026-12-29 |

### Tethering

| Test | Where | Result |
|---|---|---|
| With the cable in, a press of ON/OFF does not stop my photos, and the Debug Log records it. | Emulator | passed, 2026-12-29 |
| The camera still switches off when the cable comes out, and by ON/OFF with no cable. | Emulator | passed, 2026-12-29 |
| Each photo that I take with the shutter button lands in my folder on the Mac, whole and once, and the camera's screen shows live view when I stop. | Camera | passed, 2026-12-29 |

### USB update

| Test | Where | Result |
|---|---|---|
| The camera lights its screen before it writes the new firmware. | Emulator | passed, 2026-12-29 |
| The camera refuses to write a firmware that it did not check. | Emulator | passed, 2026-12-29 |

### Webcam

| Test | Where | Result |
|---|---|---|
| No other part of the firmware writes where the camera keeps its list of frames. | Emulator | passed, 2026-12-29 |
| My Mac shows the camera in Full HD at 30 frames a second. | Camera | passed, 2026-12-29 |
| The picture never stands still for more than half a second. | Camera | passed, 2026-12-29 |
| The Mac has each picture at once: half of them within 50 ms. | Camera | passed, 2026-12-29 |
| The webcam writes nothing to my card. | Camera | passed, 2026-12-29 |
| When I stop the webcam, the camera ends its recording, and its screen shows live view again. | Camera | passed, 2026-12-29 |
| The Mac gets each frame once and whole, by the camera's own list of frames. | Camera | passed, 2026-12-29 |
| The webcam starts on a camera that I switched on with another function, such as Magnify, on my movie button, and the button magnifies after it, with the cable still in. | Camera | passed, 2026-12-29 |
| The webcam starts when my movie quality is Motion JPEG. | Camera | passed, 2026-12-29 |
| A photo that I take from the Mac during the stream lands in my folder, whole and once. | Camera | passed, 2026-12-29 |
| After a photo, the webcam's picture comes back. | Camera | passed, 2026-12-29 |
| When the camera goes off in the middle of the stream and comes back, the picture comes back by itself. | Camera | passed, 2026-12-29 |
| A movie that I record with the movie button, with the cable in, is saved whole on the card (the test itself gives the button this function). | Camera | passed, 2026-12-29 |

### Camera restore

| Test | Where | Result |
|---|---|---|
| After a test session my camera has my settings, my shooting mode and my card again. | Camera | passed, 2026-12-29 |

## Failures with no known cause

These tests failed once and passed in every run after that:

- **Card over USB**, 2026-12-28: My computer puts a file on the card through the camera, byte for byte. The file on the card read back wrong for about 16 seconds, and right after that.
- **Card over USB**, 2026-12-28: My computer takes that file off the card again, and no other. The file on the card read back wrong for about 16 seconds, and right after that.

## What was not tested

- **USB update**, needs a person: I update the camera over USB with its screen lit, and then it runs the new version.
- **Webcam**, a long run: The webcam streams for an hour and more, past two resets of the movie's tables, until the camera's heat stays level.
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
