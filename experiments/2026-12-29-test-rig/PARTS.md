# Rig parts

This page lists the parts on the rig, unused parts, and measurements for the servo and servo horns. "The Olympus" is the E-PM2 on the rig. See [BUILD.md](BUILD.md) for how to use them, and update this page when any part changes.

## On the rig

| Part | Source | What it does |
| --- | --- | --- |
| Raspberry Pi Zero W with card and supply | – | Runs the rig. Use a supply of 2.5 A or more |
| USB OTG host cable (micro-B male to A female) | Adafruit 1099 | Connects the Olympus USB cable to the Pi |
| 2x20 pin header (to solder) | Adafruit 2822 | Provides pins on the Pi |
| SG90 micro servo, 180 degrees (Miuzei, pack of 4) | Amazon B0HKVTDXGH | One presses ON/OFF; the rest are spares |
| 4700 uF 10 V electrolytic capacitor | Adafruit 1589 | Bridges the servo 5 V and ground lines to reduce voltage dips |
| Mini breadboard (two 5 x 20 hole blocks, no power rails) | Amazon | Connects the servo, capacitor, and lamp wires |
| Jumper wires | Amazon; Adafruit 1954 | Connect the Pi's pins, the breadboard, the servo, and the lamp |
| White LED backlight module (45 x 86 mm) | Adafruit 1621 | Serves as the lamp |
| 220 ohm resistor (pack of 25) | Adafruit 2780 | Connects in series with the lamp |
| innomaker CAM-OV5647 camera module, 5 MP, manual-focus M12 lens (f 2.8 mm, 72 degrees across) | Amazon B07G9VLPZH | Serves as the Pi camera (includes a Pi Zero film cable) |
| FocusFoto BLS-5 dummy battery (USB-A, 5 V at 2 to 4 A in, 8 V out) | Amazon B092QHJVDT | Powers the Olympus |
| 1/4"-20 x 3/8" camera screw and M3 screws | – | See [harness/README.md#screws](harness/README.md#screws) |
| Printed frame | [harness/README.md](harness/README.md) | Holds all parts |

## Not used

| Part | Why |
| --- | --- |
| Two relays (Adafruit 4409) with cables (Adafruit 3894) | The rig omits relays for the USB cable and dummy battery because tests rarely need them; unplug the cable manually instead. A relay in the 5 V wire acts as an unplug, but the soldered cable loses data ([NOTES.md](NOTES.md)). The scripts in [relay/](relay/) belong to it. |
| Micro-USB hub with Ethernet (Terminus 1a40:0101) | Caused USB link resets and read errors between the Pi and the Olympus. |
| Raspberry Pi Camera Module 3 Wide | Not purchased; the OV5647 Pi camera replaces it. |
| Spyder color checker | Requires a light with CRI 95 or higher, which the rig lacks. |

## Servo

The following specifications come from the servo box.

| Specification | Value |
| --- | --- |
| Size (L x W x H) | 32 x 12 x 30 mm |
| Weight | 14 g |
| Horn spline | 21 teeth, 4.9 mm |
| Wire | 250 mm, FUT or JR plug |
| Speed (no load) | 0.08 s per 60 degrees at 4.8 V; 0.06 s at 6.0 V |
| Peak stall torque | 1.4 kg·cm at 4.8 V; 1.9 kg·cm at 6.0 V |
| Stall current | 500 to 750 mA, ±10 % |
| Pulse range | 500 to 2500 µs for 180 ± 3 degrees (dead band 5 µs) |
| Temperature | -25 to 70 °C |

## Servo horns

Each bag includes a 4-arm cross horn, a single-arm horn, a double-arm horn, one short shaft screw, and two longer flanged mounting screws. The rig uses the single-arm horn, which slides into the lever tunnel. All measurements below are in millimeters, read from caliper photos (±0.15 mm unless stated).

| Horn | Dimension | Value (mm) |
| --- | --- | --- |
| Single-arm | Length (tip to hub end) | 19.5 |
| Single-arm | Hub (across) | 6.95 |
| Single-arm | Total height (hub stands 2.6 past arm) | 3.9 |
| Single-arm | Arm thickness | 1.30 (±0.1) |
| Single-arm | Arm width at hub (from photo scale) | 4.5 (±0.3) |
| Single-arm | Arm width at tip (from photo scale) | 3.7 (±0.3) |
| Single-arm | Holes (from photo scale) | Six 1.05 mm holes, 2.07 apart, first 4.6 from shaft (±0.3) |
| Cross | Span across long arms | 34.45 |
| Cross | Span across short arms | 17.0 |
