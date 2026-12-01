# User guide

## Connecting

1. Connect the K3's RS-232 port to the computer (a USB-serial adapter is fine).
2. On the K3, check CONFIG:RS232. The app defaults to 38400 baud.
3. Start `k3panel`, pick the port and baud in the toolbar, and click **Connect**.
   Use `↻` to rescan if you plugged the adapter in after starting.

The port, baud rate, window size and tuning step are remembered between runs
(`~/.config/k3panel/k3panel.conf` on Linux).

Only one program can have the serial port open. Close other CAT software (logging programs, K3
Utility) first, or use a virtual serial port splitter.

To try things out without a radio, pick **Simulator (no radio)** or start with `--port sim`.

### What the app changes on the radio

On connect it sends `K31;AI2;`, which turns on extended CAT replies and makes the radio report
front-panel changes as they happen. On disconnect (or closing the window) it sets `AI` and `K3`
back to what they were. It never sends `PS0` (power off).

While connected it polls TX state, both VFO displays and the meter about every 200 ms, and other
settings in a slow rotation. That's a few hundred bytes a second, which is fine at 38400.

## The panel

Everything on the panel works like the radio's front panel.

**Keys.** Click to tap. Long-press (about half a second) or right-click to hold. White legends
are the tap function, yellow legends under the keys are the hold function. The keys use the K3's
own switch emulation, so they do exactly what the real key does, including entering menus.

**VFO knobs.** Drag in a circle or use the mouse wheel. The step comes from the toolbar's
**Tuning step** box. When a VFO is showing something other than a frequency (a menu, for
example), the knob scrolls through that instead.

**Multifunction knobs** (SHIFT/LO CUT, WIDTH/HI CUT, SPEED/MIC, CMP/PWR). Turn to adjust.
Click to switch between the two functions; the green LEDs show which one is active. Hold for
the yellow function (NORM, I/II, DELAY, MON).

**AF and RF/SQL.** The inner knob is the main receiver's AF or RF gain. The outer ring is SUB
AF and SUB RF gain if you have a sub receiver; without one, the RF ring is squelch. Both stop at
the bottom two dots, like the real pots.

**RIT/XIT knob.** Turns the offset. CLR clears it.

**REV.** The K3 only reverses A and B while its physical key is held, and that can't be done over
CAT. So in the app, hold REV to swap the VFO A and B frequencies and keep the key down; tap it to
swap them back. If you disconnect while it's latched, the frequencies are swapped back first.

**POWER.** Connects or disconnects the panel. It never switches the radio off.

## The display

The LCD mirrors the radio:

- VFO A is copied directly from the radio's display, so menus, NB levels, error messages and the
  like show up exactly as they do on the radio.
- VFO B shows the B frequency, menu values, or decoded CW/RTTY/PSK text. Special characters
  (slashed zero, Δ, antenna, and so on) are drawn like the radio's.
- The bargraph shows the S-meter in receive. In transmit it shows SWR and RF power (or, with the
  meter set to CMP/ALC, ALC only: the radio doesn't report compression over CAT).
- The icons show the mode, VOX, QSK, antenna, RX ANT, ATU, RIT, XIT, SUB, SPLIT, AGC, ATT, PRE,
  NB, NR, NTCH, VFO locks, and the crystal filter (FL1–FL5).
- The passband graphic shows the filter width and shift, stepped the same way as on the radio.

CWT's tuning bars aren't available over CAT, so they aren't shown.

## Tuning from the keyboard and mouse

| Action | What it does |
|---|---|
| Scroll over a VFO frequency on the LCD | Tune that VFO. Hold Shift for 10× the step. |
| Double-click a VFO frequency | Type a frequency: `14.074` (MHz), `14074.5` (kHz), `14074000` (Hz), or with `MHz`/`kHz` |
| ↑ / ↓ | Tune VFO A one step |
| PgUp / PgDn | Tune VFO A ten steps |
| **Esc** | Send `RX;` (stop transmitting). Works whatever has focus. |

## Transmitting

XMIT, TUNE (hold XMIT), ATU TUNE and the message keys M1–M4 transmit, just like on the radio. The TX LED follows the radio's own TX state. Esc always returns the radio to receive.

## Console

Toolbar → **Console** shows the CAT traffic. Polling is hidden unless you tick **Show polling**.
You can type commands in the box at the bottom (for example `FA;` or `MD2;`). They go straight to
the radio, so be careful with anything that transmits or changes settings.

## Troubleshooting

**Port won't open.** Check another program doesn't have it, and that your user is in the
`dialout` (or `uucp`) group.

**Connects but nothing updates.** Check the baud rate matches CONFIG:RS232 on the radio.

**Some values are missing on the LCD.** Some things (CWT bars, compression level) aren't sent over
CAT at all.

**The executable takes a few seconds to open.** It unpacks itself on each launch. That's normal.
