# K3 Panel

Remote front panel for the Elecraft K3 over its serial CAT port, plus an optional P3-style
panadapter using an SDRplay RSP on the IF output.

[Screencast_20261130_195745.webm](https://github.com/user-attachments/assets/a353b245-3e40-4e6c-9020-874ad3f06325)

![K3 Panel](docs/k3panel.png)

![Panadapter](docs/p3.png)

Not affiliated with Elecraft. Elecraft, K3 and P3 are their trademarks. The panel is drawn in code;
no Elecraft artwork is included.

## Documentation

- [User guide](docs/user-guide.md): connecting, the panel, the display, troubleshooting
- [Panadapter](docs/panadapter.md): hardware, controls, menu
- [Building and releasing](docs/building.md): running from source, the standalone executable, releases
- [Development notes](docs/development.md): code layout and how it works

## Install

Needs Python 3.11+. Tested on Linux with an original K3 and an RSP1B.

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install .
```

Your user needs access to the serial port:

```sh
sudo usermod -aG dialout $USER    # uucp on Arch; log out and back in
```

For the panadapter, install the [SDRplay API 3.x](https://www.sdrplay.com/api/) and close
SDRconnect/SDRuno while it runs (only one program can use the RSP at a time).

## Run

```sh
k3panel                            # pick a port in the toolbar
k3panel --port /dev/ttyUSB0        # --baud defaults to 38400
k3panel --port sim                 # simulated radio

k3panel-pan --port /dev/ttyUSB0    # panadapter on its own
k3panel-pan --port sim --sdr sim
```

The toolbar's P3 Panadapter button opens the panadapter alongside the panel, sharing the same serial
connection.

## Using it

- Click a key to tap it. Long-press or right-click to hold.
- Drag or scroll the knobs. The outer ring of AF/RF is SUB (squelch if there's no sub receiver).
- Scroll over a VFO frequency to tune; Shift for 10x. Double-click to type a frequency.
- REV: hold to latch, tap to release. The K3 can't hold REV over CAT, so this swaps VFO A and B.
- Esc always sends `RX;`.
- Toolbar → Console shows the raw CAT traffic.

XMIT, TUNE, ATU TUNE and the message keys transmit, just like on the radio.

Panadapter: feed the P3's IF OUT (switch ON) or the K3's IF output into the RSP. Click the spectrum to
tune VFO A, right-click for VFO B. The keys work like the P3's; FN1–FN8 are Peak, Fixed/Track,
Freeze, AutoRef, Span−, Span+, Clear, Wfall.

## Notes

On connect the app sets `K31;AI2;` and polls TX state, display and meter about every 200 ms. It puts the
original `AI`/`K3` modes back on disconnect. Keys use the K3's `SWT`/`SWH` switch emulation; knobs set
values directly (`FA`, `AG`, `IS`, `BW`, …).

## Standalone executable (Linux)

```sh
packaging/build.sh                 # -> dist/k3panel, about 53 MB
```

Runs without Python on x86-64 Linux with glibc 2.28+ (Ubuntu 20.04, Debian 10, RHEL 8 or newer).
Everything it downloads stays in `build/`. Run `./k3panel` for the panel or `./k3panel p3` for the
panadapter. On X11 the target needs `libxcb-cursor0`. The SDRplay API isn't bundled.

## Tests

```sh
python -m unittest discover -s tests -t .
```

## Licence

MIT, see `LICENSE`. Bundled Liberation fonts: SIL OFL 1.1 (`k3panel/fonts/`). PySide6/Qt (LGPLv3) and NumPy (BSD) are
used unmodified. The SDRplay API is SDRplay's and isn't included.
