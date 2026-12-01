# ESPET single-enclosure handoff

## Current design

The design is now one device built around the measured 830-hole, 163 × 55 mm breadboard. The 40 mm speaker and battery board are attached to the rear of that breadboard with double-sided tape (粘纸); they do **not** get their own printed compartment or a second model.

The printable enclosure is a serviceable case with two removable parts:

- `base`: a rear tray that supports the one breadboard assembly and has a rear speaker grille.
- `cover`: one shallow front faceplate, held to the base with four M3 screws and a locating lip.

Remove the cover to work on the breadboard, wiring, speaker, or battery. The base remains the single back shell of the same device.

## Cover fastening

Use four **M3 × 30 mm countersunk machine screws** and four standard **M3 hex nuts**:

1. Press one nut into each hexagonal recess in the base's four side-edge posts. The posts sit outside the breadboard footprint, so they do not block the board.
2. Put the breadboard assembly in the base and align the cover's locating lip.
3. Insert the four screws through the recessed holes on the cover exterior and tighten them into the nuts.

The M3 heads sit recessed/flush with the cover. No glue or heat-set insert is required, and the case can be reopened whenever the breadboard needs service.

The cover is a hollow tray. Its central joining face is deliberately open; only a four-sided 1.2 mm locating ring projects into the base to keep the halves aligned.

## Source and export

`espet_enclosure.scad` is the authoritative parametric model. The matching printable files have been exported without OpenSCAD:

- `base.stl` — watertight, 180 × 32 × 65 mm.
- `cover.stl` — watertight, 180 × 32 × 65 mm; its 4 mm locating lip overlaps the base when assembled.

For future size changes, edit the SCAD file and either render it in OpenSCAD or run `python3 export_stl.py` after installing its documented Python dependencies.

The previous two-layer STLs are retained only at `archive/two_layer_concept/`. Do not print them for this revision.

## Nominal dimensions

The default model uses the measured 163 × 55 mm 830-hole breadboard envelope, with 1 mm installation clearance. The assembled outer case is 180 × 60 × 65 mm. The 32 mm-deep base reserves 25 mm behind the board for the taped speaker/battery stack; the 28 mm cover protects the component side.

## Included openings

The single enclosure retains all openings from the superseded two-layer concept:

- Front cover: OV2640 camera, SSD1306 OLED, microphone, and push-to-talk button. The unused LED opening has been removed.
- Rear base: 40 mm speaker grille.
- Battery base: top openings for the battery switch and charging port.
- Battery base: six independent rear-right ventilation slots behind the charging/boost electronics.
- The battery USB-A output and ESP32 USB-C are connected internally by a short cable, so neither receives an external opening. Remove the cover when a wired ESP32 flash/debug connection is needed.

The dimensions and positions are parameterized in `espet_enclosure.scad`. Check the actual connector positions against the printed layout before printing at final quality.

## Before printing

1. Measure the actual breadboard, battery board, taped stack depth, connector locations, and front-component positions.
2. Update `CAMERA`, `OLED`, `BUTTON`, `MIC`, `SPEAKER`, and the battery-vent values in `espet_enclosure.scad` if the real hardware placement differs.
3. Print a low-infill base test first. Verify that the taped hardware clears both the speaker grille and the battery ventilation slots.
4. Use four M3 screws (about 10–12 mm, depending on final print and insert choice) to make the cover removable.

## Hardware intent

- Speaker: taped to the back of the breadboard and aligned to the base's rear grille.
- Battery board: taped beside or below the speaker on the same rear face; it is removable with the breadboard assembly.
- USB/power: the left-side service opening is intentionally oversized and should be tailored to the actual plug and charging connector.
- No separate external cable or second enclosure is part of this model.
