# Panadapter

A P3-style spectrum and waterfall for the K3, using an SDRplay RSP to sample the K3's IF.

## Hardware

- An SDRplay RSP. The RSP1B is tested; other RSPs using the API 3.x should work.
- The IF signal, from either:
  - the P3's rear **IF OUT** jack, with the P3's IF OUT switch set to ON, or
  - the K3's IF output (on the KXV3).
- A coax lead from there to the RSP's antenna input.

Install the [SDRplay API 3.x](https://www.sdrplay.com/api/) from SDRplay. Nothing else is needed:
the app talks to the API library directly.

Only one program can use the RSP at a time, so close SDRconnect, SDRuno or anything else using it.
The SDRplay API service has to be running; SDRplay's installer sets it up.

## Running it

From K3 Panel: click **P3 Panadapter** in the toolbar. It opens in its own window and shares the
panel's serial connection.

On its own:

```sh
k3panel-pan --port /dev/ttyUSB0     # its own CAT connection
k3panel-pan --port sim --sdr sim    # no radio, no SDR
```

`--sdr rsp` or `--sdr sim` picks the IQ source. Without it, the last one used is picked.

With the standalone executable, use `./k3panel p3` (or a symlink named `p3pan`).

Press **POWER** to start or stop the SDR.

## How it's tuned

The K3's IF is 8.215 MHz. The RSP is tuned 150 kHz below that and samples at 1 MS/s, so its DC
spike stays off-screen. The exact IF centre is read from the radio (`FI`).

The K3's IF is inverted on every band except 6 m. The app flips the spectrum to match automatically.
If it looks backwards, change **IF Invert** in the menu.

## Controls

The keys work like the P3's. Click to tap, long-press or right-click to hold.

| Key | Tap | Hold |
|---|---|---|
| DISPLAY | Waterfall on/off | AVERAGE (SELECT sets it) |
| REF LVL | SELECT sets the reference level | SCALE |
| SPAN | SELECT sets the span (2–200 kHz) | CENTER |
| MKR A | Marker A on; SELECT moves it | MKR B |
| SELECT knob | Turn: adjust the selected item. Tap: QSY to the marker, or edit a menu item | Undo the last QSY |
| POWER | Start/stop the SDR | |
| FN1–FN4 | Peak, Fixed/Track, Freeze, AutoRef | FN5–FN8: Span−, Span+, Clear, Wfall height |
| MENU | Open the menu | Function-key labels on/off |

Pressing a select key a second time deselects it. Pressing a marker key again while it's selected
turns that marker off.

With the mouse:

- Click the spectrum or waterfall to tune VFO A there. Right-click to tune VFO B.
- Scroll over it to tune VFO A.

Hold SELECT afterwards to jump back to where you were.

## Menu

Open with MENU. Turn SELECT to move, tap SELECT to edit an item, turn to change it, tap again to
finish.

| Item | What it does |
|---|---|
| SDR Source | RSP or the built-in simulator |
| LNA State | RSP front-end gain state (0 = most gain) |
| IF Gain Red | RSP IF gain reduction, 20–59 dB |
| SDR AGC | RSP's own AGC on/off |
| IF Invert | Auto, inverted or normal |
| Freq Cal | Frequency correction, in 10 Hz steps |
| Level Cal | Level offset for the dB scale |
| Average | Spectrum averaging (Off, 1–20) |
| Wfall Ht | How much of the screen the waterfall uses |
| Peak Hold | Peak trace on/off |
| Tracking | Follow VFO A, or stay fixed |
| Fn Labels | Show the FN key labels on screen |

Settings are remembered between runs.

## Troubleshooting

**"SDRplay API library not found".** Install the SDRplay API and make sure its service is running.

**No RSP found.** Another program has it open (usually SDRconnect or SDRuno), or the service isn't
running.

**Signals are mirrored.** Change **IF Invert**.

**Everything is a bit off frequency.** Adjust **Freq Cal**.

**Overload warning.** Raise IF gain reduction or the LNA state, or add attenuation in the IF line.
