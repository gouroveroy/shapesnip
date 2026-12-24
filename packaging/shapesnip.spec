# Build with: pyinstaller packaging/shapesnip.spec
import re
import sys
from pathlib import Path

root = Path(SPECPATH).parent
version = re.search(r'__version__ = "(.+)"', (root / "shapesnip/__init__.py").read_text("utf-8"))[1]
icon = str(root / "packaging/icon.png")  # converted for each system by Pillow

analysis = Analysis(
    [str(root / "shapesnip/__main__.py")],
    pathex=[str(root)],
    # Loaded by name at run time, so PyInstaller cannot see them.
    hiddenimports=["Xlib.support.unix_connect", "Xlib.ext"] if sys.platform.startswith("linux") else [],
    excludes=["tkinter", "matplotlib", "PIL", "pytest", "IPython"],
)
# OpenCV's video codecs and Qt's translations are never used.
analysis.binaries = [item for item in analysis.binaries if "videoio_ffmpeg" not in item[0]]
analysis.datas = [item for item in analysis.datas if "translations" not in Path(item[0]).parts]

executable = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="ShapeSnip",
    icon=icon,
    console=False,
    upx=False,
)
folder = COLLECT(executable, analysis.binaries, analysis.datas, name="ShapeSnip", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        folder,
        name="ShapeSnip.app",
        icon=icon,
        version=version,
        bundle_identifier="io.github.shapesnip",
        info_plist={
            "LSUIElement": True,  # lives in the menu bar, not the Dock
            "NSHighResolutionCapable": True,
            "NSScreenCaptureUsageDescription": "ShapeSnip takes pictures of the screen when you ask it to.",
        },
    )
