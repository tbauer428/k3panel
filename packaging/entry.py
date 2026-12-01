"""Single-executable launcher: `k3panel` opens the K3 panel; `k3panel p3 ...` (or a link named
`p3pan`) opens the standalone P3 panadapter."""
import os
import sys


def run() -> int:
    name = os.path.basename(sys.argv[0]).lower()
    if "p3" in name or "pan" in name.replace("panel", ""):
        from k3panel.pan.__main__ import main
        return main(sys.argv[1:])
    if len(sys.argv) > 1 and sys.argv[1].lower() in ("p3", "pan", "panadapter"):
        from k3panel.pan.__main__ import main
        return main(sys.argv[2:])
    from k3panel.app import main
    return main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(run())
