# Carrier renders

3D renders of the rev A carrier, made with `kicad-cli pcb render` (KiCad 10.0.9).

| File | Shows |
|---|---|
| `1a-bare-board-top.jpg` | Bare board, front |
| `1b-bare-board-back.jpg` | Bare board, back |
| `1c-bare-board-angle.jpg` | Bare board, angled |
| `2a-jlcpcb-assembled-top.jpg` | The 26 SMD parts JLCPCB fits, buttons included, front |
| `2b-jlcpcb-assembled-angle.jpg` | The 26 SMD parts JLCPCB fits, angled |
| `3a-carrier-hand-soldered-top.jpg` | Plus the hand-soldered sockets and JP3 header, front |
| `3b-carrier-hand-soldered-angle.jpg` | Plus the hand-soldered parts, angled |
| `4a-complete-device-top.jpg` | Complete device, front |
| `4b-complete-device-angle.jpg` | Complete device, angled |
| `4c-complete-device-angle-2.jpg` | Complete device, from the USB-C corner |
| `4d-complete-device-side.jpg` | Complete device, side view from the bottom edge |

The hand-soldered stage fits the I2C display socket in J3 and leaves J7 empty. J1 and J2
are shown as 2x8 female sockets, since their footprints carry pin-header models.

The complete device adds the S2 Mini, a 0.96" OLED in J3, a jumper cap on JP3 in the 3V3
position, and a microSD card in J5. These four are simplified stand-in models, built from
LOLIN's S2 Mini v1.0.0 drawings and typical 0.96" OLED module dimensions. The text on the
OLED is illustrative. The tactile switches are a simple stand-in too, drawn from XKB's
TS-1102S drawing, because KiCad's library has no 3D model for that part.

Pictures 1a to 2b show the current board. The later ones are from before the labels were enlarged,
and the 3D models they use aren't in the repo. The switches in 2a and 2b are KiCad's model of a
similar 6 mm switch, the TL3301.
