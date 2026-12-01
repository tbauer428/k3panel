# Building and releasing

## Running from source

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
k3panel --port sim
```

`pip install -e .` installs the `k3panel` and `k3panel-pan` commands and picks up code changes
without reinstalling. `python -m k3panel` and `python -m k3panel.pan` work too.

## Standalone Linux executable

```sh
packaging/build.sh
```

This produces `dist/k3panel`, a single file of about 53 MB that runs without Python or Qt.

What the script does:

1. Makes a tools venv in `build/tools` and installs [uv](https://github.com/astral-sh/uv) there.
2. Downloads a portable CPython 3.13 (python-build-standalone, plain x86-64) into `build/python`.
3. Installs PySide6 6.9.x, NumPy and PyInstaller into `build/venv` from the official wheels.
4. Runs PyInstaller with `packaging/k3panel.spec`.

Nothing is installed system-wide, and the first run needs an internet connection. Delete `build/`
to start clean; `build/uv-cache` is safe to delete at any time.

### Why it's built this way

The goal is one file that runs on older machines:

- **No host libraries.** The spec drops any library that didn't come from `build/`. Distribution
  Python and Qt builds are often compiled for newer CPUs and newer glibc, and would break the
  executable on older machines.
- **PySide6 is pinned to 6.9.x.** 6.10 and later need glibc 2.34; 6.9 needs 2.28.
- **Unused Qt modules and plugins are dropped** (QML, Quick, network, translations, and so on).

The result needs glibc 2.28 or newer: Ubuntu 20.04, Debian 10, RHEL 8 or newer.

To check what glibc a build needs, start it, then look at the highest `GLIBC_` symbol in its
unpacked copy while it's running:

```sh
export TMPDIR=$(mktemp -d)
QT_QPA_PLATFORM=offscreen ./dist/k3panel --port sim &   # unpacks into $TMPDIR/_MEI*
sleep 4
find "$TMPDIR" -name '*.so*' -exec objdump -T {} \; | grep -o 'GLIBC_2\.[0-9]*' | sort -t. -k2 -n -u | tail -1
kill %1
```

### One executable, two programs

`packaging/entry.py` picks the program:

- `k3panel` opens the panel.
- `k3panel p3 ...`, or the executable run as `p3pan` (a symlink), opens the panadapter.

### Fonts

The panel uses Liberation Sans and Serif. They're bundled in `k3panel/fonts/` (SIL OFL) and loaded
at startup, so the panel looks the same on machines without them.

## Making a release

1. Make sure the tests pass: `python -m unittest discover -s tests -t .`
2. Bump `version` in `pyproject.toml` and commit.
3. Build and package:

   ```sh
   packaging/build.sh
   tar -czf k3panel-linux-x86_64.tar.gz -C dist k3panel
   sha256sum k3panel-linux-x86_64.tar.gz > k3panel-linux-x86_64.tar.gz.sha256
   ```

   The archive keeps the executable bit, which a bare file download loses.

4. Create the release (this also creates the tag):

   ```sh
   gh release create vX.Y.Z --target main --title vX.Y.Z --notes-file notes.md \
       k3panel-linux-x86_64.tar.gz k3panel-linux-x86_64.tar.gz.sha256
   ```

## Other platforms

The code is plain Python and Qt and should run on Windows and macOS from source; it hasn't been
tested there. An executable has to be built on the platform it's for. `build.sh` is Linux-only;
on Windows or macOS, install PySide6, NumPy and PyInstaller and run
`pyinstaller packaging/k3panel.spec` (the spec's library filter may need adjusting).

The SDRplay API isn't redistributable, so it's never bundled.
