# PyInstaller spec for the macOS app (M14). Run through scripts/build_macos.sh.
import os

from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [("../../frontend/dist", "frontend_dist")]
binaries = []
hiddenimports = collect_submodules("app") + collect_submodules("uvicorn")
for pkg in ("tree_sitter_language_pack", "tree_sitter", "app"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["../app/desktop.py"],
    pathex=[".."],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["pytest", "ruff"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Diagramma", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Diagramma")
app = BUNDLE(
    coll,
    name="Diagramma.app",
    icon="Diagramma.icns",
    bundle_identifier="local.diagramma.app",
    info_plist={
        "CFBundleDisplayName": "Diagramma",
        "CFBundleShortVersionString": os.environ.get("DIAGRAMMA_VERSION", "0"),
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "11.0",
    },
)
