# Development notes

## Layout

| Path | What it is |
|---|---|
| `k3panel/protocol.py` | CAT framing, parsing and command formatting. No Qt. |
| `k3panel/transport.py` | Serial port (QtSerialPort) and the simulator transport |
| `k3panel/sim.py` | A simulated K3, enough to drive the whole UI |
| `k3panel/radio.py` | `Radio`: state dictionary, polling, setting values, key taps/holds |
| `k3panel/kit/` | Shared drawing kit: `Surface` (scalable painted widget with keys, knobs, hot regions), `painting.py` (keys, knobs, segment fonts), `fonts.py` |
| `k3panel/ui/` | The K3: `k3front.py` (panel), `lcd.py` (display), `window.py` (main window, toolbar, console) |
| `k3panel/pan/` | The panadapter. Doesn't import from `ui/`. |
| `tests/` | Unit tests |

## Running the tests

```sh
python -m unittest discover -s tests -t .
```

`test_sdrplay_layout.py` compiles a small C program against the SDRplay headers to check the ctypes
structures match. It's skipped unless `gcc` and `/usr/include/sdrplay_api.h` are present.

For GUI work, run against the simulator: `python -m k3panel --port sim`. To keep test runs from
overwriting your saved settings, point `XDG_CONFIG_HOME` somewhere else:

```sh
XDG_CONFIG_HOME=/tmp/k3test python -m k3panel --port sim
```

To render without a display: `QT_QPA_PLATFORM=offscreen`.

## How the radio side works

`Radio` keeps everything it knows in `radio.state`, a flat dictionary (`vfo_a`, `mode`, `bw`,
`shift`, `tx`, `ds`, `db`, …), and emits `updated` with the fields that changed.

**Polling.** Every 200 ms it sends `TQ;DS;DB;BG;` (plus `SW;` while transmitting) and a few
commands from `SLOW_POLL`, which cycles through everything else. With `AI2` on, the radio also
reports front-panel changes as they happen.

**Setting values.** `radio.set(field, value)` updates the local state at once and queues the
command. Quick knob turns are coalesced into one command. For a short time after a local change,
stale reports from the radio for that field are ignored, so knobs don't jump back.

**Keys.** `radio.tap(code)` and `radio.hold(code)` send `SWTnn;` and `SWHnn;`. The codes are in
the K3 Programmer's Reference and in `k3front.py`.

**Disconnect.** `radio.close()` flushes pending writes and restores the radio's original `AI` and
`K3` modes.

Rules worth keeping:

- Never send `PS0` (power off).
- Anything that might transmit should only happen from an explicit user action.
- Restore any mode you change on the radio when disconnecting.

## How the panel is drawn

Everything is painted with QPainter in fixed design coordinates and scaled to the window. In
`k3front.py`, `R(x, y, w, h)` and `P(x, y)` take coordinates in a 1400 px-wide reference layout.

- `paint_background` draws the static parts (panel, silkscreen, legends) and is cached until
  the window is resized.
- `paint_dynamic` draws the LCD and LEDs.
- Keys and knobs are drawn last.

The LCD (`lcd.py`) is drawn at its own logical size (860×202) and scaled into the bezel. Some
details:

- **VFO A** uses a 7-segment font, VFO B a 14-segment font. Both tables are in `painting.py`. The
  lower-case letters in `SEG14` are the K3's special symbols from the `DB` command.
- **The passband graphic** has 13 fixed segments. `filter_span()` maps width and shift to bar
  units, calibrated against a real radio. `filter_lit()` turns that into lit segments, following
  the radio's rules: the triangle block is shown whole or as three triangles, and outer bars light
  only when fully covered.

## Panadapter

- `sources.py`: IQ sources. `SdrplaySource` uses the SDRplay API through `sdrplay.py` (ctypes);
  `SimSource` makes test signals.
- `dsp.py`: windowed FFT, IF↔RF frequency mapping (`IfMapping`, including IF inversion), binning to screen columns.
- `panadapter.py`: `Panadapter` holds the state: span, reference, markers, menu, waterfall.
- `p3front.py` draws it, and `window.py` (`P3Window`) hosts it, standalone or shared with the main window.

The panadapter only needs a `Radio`, so it runs standalone or inside K3 Panel without changes.
