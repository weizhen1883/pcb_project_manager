# -*- mode: python ; coding: utf-8 -*-
"""Cross-platform one-folder build for PCB Project Manager."""

import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve()
ENTRY_POINT = ROOT / "src" / "pcb_project_manager" / "__main__.py"
SOURCE_ROOT = ROOT / "src"
legal_datas = [
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
    (str(ROOT / "DISTRIBUTION_CHECKLIST.md"), "."),
    (str(ROOT / "LICENSES"), "LICENSES"),
]
build_manifest = os.environ.get("PCB_PM_BUILD_MANIFEST")
if build_manifest:
    legal_datas.append((build_manifest, "."))

qt_hidden_imports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]

a = Analysis(
    [str(ENTRY_POINT)],
    pathex=[str(SOURCE_ROOT)],
    binaries=[],
    datas=legal_datas,
    hiddenimports=qt_hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtCharts",
        "PySide6.QtDataVisualization",
        "PySide6.QtGraphs",
        "PySide6.QtPdf",
        "PySide6.QtPdfWidgets",
        "PySide6.QtQuick3D",
        "PySide6.QtVirtualKeyboard",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
    ],
    noarchive=False,
    optimize=0,
)

# Qt's generic plugin collection can pull optional modules through the virtual
# keyboard input-context plugin even though this Widgets application never
# imports them. Filter both destination and source paths before assembly. The
# build verifier independently rejects these families if a future hook changes.
forbidden_qt_fragments = (
    "qtcharts",
    "qtdatavisualization",
    "qtgraphs",
    "qtpdf",
    "qpdf",
    "qtquick3d",
    "qtquicktimeline",
    "qtvirtualkeyboard",
    "qtwebengine",
)

# PyInstaller's generic PySide hooks collect optional runtime islands and
# codecs even when this Widgets-only application never imports or uses them.
# Removing them shrinks the artifact and the third-party attribution surface.
unused_qt_fragments = (
    "qtqml",
    "qtquick",
    "qtopengl",
    "qtsvg",
    "qtnetwork",
    "plugins/imageformats",
    "plugins/iconengines",
    "plugins/networkinformation",
    "plugins/tls",
    "qtuiotouchplugin",
    "/translations/",
)


def allowed_bundle_entry(entry):
    identity = " ".join(str(part) for part in entry[:2]).lower()
    identity = identity.replace("\\", "/")
    identity = identity.replace("qt6", "qt").replace("qt5", "qt")
    excluded_fragments = forbidden_qt_fragments + unused_qt_fragments
    return not any(fragment in identity for fragment in excluded_fragments)


a.binaries = [entry for entry in a.binaries if allowed_bundle_entry(entry)]
a.datas = [entry for entry in a.datas if allowed_bundle_entry(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PCBProjectManager",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

collection = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PCBProjectManager",
)

if sys.platform == "darwin":
    app = BUNDLE(
        collection,
        name="PCBProjectManager.app",
        bundle_identifier="com.nirva.pcb-project-manager",
        info_plist={
            "CFBundleDisplayName": "PCB Project Manager",
            "NSHighResolutionCapable": True,
        },
    )
