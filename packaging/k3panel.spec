# PyInstaller spec: one self-contained Linux executable for K3 Panel + P3 panadapter.
# Build with packaging/build.sh (portable Python, official wheels -> runs on older distros/CPUs).
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# Qt pieces this app never touches (we only use QtCore/QtGui/QtWidgets/QtSerialPort)
QT_DROP = tuple("libQt6" + m for m in (
    "Network", "Qml", "Quick", "Pdf", "Svg", "VirtualKeyboard", "Multimedia", "WebEngine", "Designer",
    "Test", "Sql"))
PLUGIN_KEEP = ("platforms", "platforminputcontexts", "xcbglintegrations",
               "wayland-shell-integration", "wayland-decoration-client", "wayland-graphics-integration-client",
               "imageformats")
PLATFORMS = ("libqxcb", "libqwayland", "libqoffscreen")   # X11, Wayland, headless

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "k3panel", "fonts"), "k3panel/fonts")],
    hiddenimports=["k3panel.app", "k3panel.pan.__main__"],
    excludes=["tkinter", "unittest", "pydoc", "doctest", "email", "http", "xmlrpc", "sqlite3",
              "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL",
              "numpy.f2py", "numpy.testing", "numpy.distutils"],
    noarchive=False,
    optimize=2,
)


def keep(entry):
    dest = entry[0].replace("\\", "/")
    # never ship this build machine's own libraries (newer glibc / CPU-tuned): only the portable
    # Python and the wheels' own libs; everything else comes from the target system
    if entry[2] == "BINARY" and not os.path.abspath(entry[1]).startswith(os.path.join(ROOT, "build") + os.sep):
        return False
    base = os.path.basename(dest)
    if any(base.startswith(lib) for lib in QT_DROP) or base.startswith(("libQt6EglFs", "libQt6EglFS")):
        return False
    if "/Qt/translations/" in dest or dest.endswith(".qm"):
        return False
    if "/Qt/plugins/" in dest:
        kind = dest.split("/Qt/plugins/")[1].split("/")[0]
        if kind not in PLUGIN_KEEP:
            return False
        if kind == "platforms" and not base.startswith(PLATFORMS):
            return False
        if kind == "imageformats" and not base.startswith(("libqico", "libqjpeg", "libqgif")):
            return False      # only PNG (built in) is really needed; keep a couple of tiny ones
    return True


a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="k3panel",
    strip=True,
    upx=False,
    console=False,
    runtime_tmpdir=None,
)
