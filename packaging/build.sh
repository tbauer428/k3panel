#!/usr/bin/env bash
# Build dist/k3panel: a single Linux x86-64 executable (K3 Panel + P3 panadapter).
#
# Uses a portable CPython (python-build-standalone, baseline x86-64) and the official PySide6/numpy
# wheels instead of the system Python, so the result runs on older distros (glibc 2.28+) and CPUs.
# Everything is kept under build/; nothing is installed system-wide.
# PySide6 is pinned to 6.9.x: 6.10+ wheels need glibc 2.34; 6.9 needs only 2.28 (Ubuntu 20.04, Debian 10, RHEL 8).
set -euo pipefail
cd "$(dirname "$0")/.."
B=$PWD/build
export UV_PYTHON_INSTALL_DIR=$B/python UV_CACHE_DIR=$B/uv-cache
if [ ! -x "$B/tools/bin/uv" ]; then
    python3 -m venv "$B/tools" && "$B/tools/bin/pip" -q install uv
fi
UV=$B/tools/bin/uv
if [ ! -x "$B/venv/bin/python" ]; then
    "$UV" venv -q --python cpython-3.13-linux-x86_64-gnu --managed-python "$B/venv"
fi
"$UV" pip install -q --python "$B/venv/bin/python" \
    "PySide6-Essentials==6.9.3" "PySide6-Addons==6.9.3" "shiboken6==6.9.3" numpy pyinstaller
"$B/venv/bin/pyinstaller" --noconfirm --clean --log-level WARN \
    --workpath "$B/pyi" --distpath dist packaging/k3panel.spec
ls -lh dist/k3panel
