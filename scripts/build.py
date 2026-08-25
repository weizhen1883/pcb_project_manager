#!/usr/bin/env python3
"""Build the native desktop bundle with the checked-in PyInstaller spec."""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SPEC_FILE = REPOSITORY_ROOT / "pcb_project_manager.spec"
FORBIDDEN_QT_COMPONENTS = {
    "Qt Charts (GPL/commercial)": "qtcharts",
    "Qt Data Visualization (GPL/commercial)": "qtdatavisualization",
    "Qt Graphs (GPL/commercial)": "qtgraphs",
    "Qt PDF (GPL/commercial)": "qtpdf",
    "Qt PDF image plugin (GPL/commercial)": "qpdf",
    "Qt Quick 3D (GPL/commercial)": "qtquick3d",
    "Qt Quick Timeline (GPL/commercial)": "qtquicktimeline",
    "Qt Virtual Keyboard (GPL/commercial)": "qtvirtualkeyboard",
    "Qt WebEngine / Chromium (unused)": "qtwebengine",
    "Qt QML (unused)": "qtqml",
    "Qt Quick (unused)": "qtquick",
    "Qt OpenGL module (unused)": "qtopengl",
    "Qt SVG module (unused)": "qtsvg",
    "Qt Network module (unused)": "qtnetwork",
    "Qt image-format plugins (unused)": "plugins/imageformats",
    "Qt icon-engine plugins (unused)": "plugins/iconengines",
    "Qt network-information plugins (unused)": "plugins/networkinformation",
    "Qt TLS plugins (unused)": "plugins/tls",
    "Qt TUIO touch plugin (unused)": "qtuiotouchplugin",
    "Qt translations (unused)": "/translations/",
}


def _normalized_component_identity(value: object) -> str:
    """Normalize Qt 5/6 library names across Windows, macOS, and Linux."""
    identity = str(value).casefold().replace("\\", "/")
    return identity.replace("qt6", "qt").replace("qt5", "qt")


def _forbidden_component_labels(value: object) -> list[str]:
    identity = _normalized_component_identity(value)
    return [label for label, fragment in FORBIDDEN_QT_COMPONENTS.items() if fragment in identity]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Build PCB Project Manager for the current operating system. "
            "Windows, macOS, and Linux must be built natively."
        )
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="clear PyInstaller's analysis cache before building",
    )
    parser.add_argument(
        "--dist-dir",
        type=Path,
        default=REPOSITORY_ROOT / "dist",
        help="output directory (default: repository dist/)",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=REPOSITORY_ROOT / "build",
        help="temporary build directory (default: repository build/)",
    )
    return parser


def _expected_output(dist_dir: Path) -> Path:
    if sys.platform == "darwin":
        return dist_dir / "PCBProjectManager.app"
    if sys.platform == "win32":
        return dist_dir / "PCBProjectManager" / "PCBProjectManager.exe"
    return dist_dir / "PCBProjectManager" / "PCBProjectManager"


def _package_version(distribution: str) -> str:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def _write_build_manifest(work_dir: Path) -> Path:
    manifest_dir = work_dir / "release-metadata"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = manifest_dir / "BUILD_MANIFEST.json"
    payload = {
        "artifact_scope": "internal-evaluation",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "operating_system": platform.system(),
        "operating_system_release": platform.release(),
        "machine": platform.machine(),
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "python_build": list(platform.python_build()),
        "python_compiler": platform.python_compiler(),
        "application_version": _package_version("pcb-project-manager"),
        "pyside6_version": _package_version("PySide6"),
        "shiboken6_version": _package_version("shiboken6"),
        "pyinstaller_version": _package_version("pyinstaller"),
        "qt_bundle_policy": ["Core", "DBus", "Gui", "Widgets"],
        "external_distribution_checklist_required": True,
    }
    manifest_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest_path


def _verify_bundle(output: Path) -> bool:
    bundle_root = output if output.is_dir() else output.parent
    required_patterns = {
        "application license": "LICENSE",
        "third-party notices": "THIRD_PARTY_NOTICES.md",
        "external distribution checklist": "DISTRIBUTION_CHECKLIST.md",
        "per-artifact build manifest": "BUILD_MANIFEST.json",
        "LGPL license": "LGPL-3.0.txt",
        "GPL license": "GPL-3.0.txt",
        "Python license": "PYTHON.txt",
        "PyInstaller license": "PYINSTALLER.txt",
    }
    if sys.platform == "darwin":
        required_patterns["Qt macOS platform plugin"] = "libqcocoa.dylib"
    elif sys.platform == "win32":
        required_patterns["Qt Windows platform plugin"] = "qwindows.dll"
    else:
        required_patterns["Qt X11 platform plugin"] = "libqxcb.so"
    missing = []
    for label, pattern in required_patterns.items():
        if not any(path.is_file() for path in bundle_root.rglob(pattern)):
            missing.append(label)
    if missing:
        print(
            "Build is missing required runtime or license files: " + ", ".join(missing),
            file=sys.stderr,
        )
        return False

    forbidden = []
    for path in bundle_root.rglob("*"):
        relative_path = path.relative_to(bundle_root)
        forbidden.extend(
            f"{label}: {relative_path}" for label in _forbidden_component_labels(relative_path)
        )
    if forbidden:
        print(
            "Build unexpectedly contains unused restricted components:\n" + "\n".join(forbidden),
            file=sys.stderr,
        )
        return False
    return True


def main(argv: Optional[Sequence[str]] = None) -> int:
    options = _parser().parse_args(argv)
    if importlib.util.find_spec("PyInstaller") is None:
        print(
            'PyInstaller is not installed. Run: python -m pip install -e ".[dev]"',
            file=sys.stderr,
        )
        return 2
    if not SPEC_FILE.is_file():
        print(f"Missing PyInstaller spec: {SPEC_FILE}", file=sys.stderr)
        return 2

    dist_dir = options.dist_dir.expanduser().resolve()
    work_dir = options.work_dir.expanduser().resolve()
    config_dir = work_dir / "pyinstaller-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = _write_build_manifest(work_dir)
    environment = os.environ.copy()
    environment["PYINSTALLER_CONFIG_DIR"] = str(config_dir)
    environment["PCB_PM_BUILD_MANIFEST"] = str(manifest_path)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
    ]
    if options.clean:
        command.append("--clean")
    command.append(str(SPEC_FILE))

    print("Building native application bundle:")
    print(" ".join(command))
    completed = subprocess.run(
        command,
        cwd=REPOSITORY_ROOT,
        env=environment,
        check=False,
    )
    if completed.returncode:
        return completed.returncode

    expected = _expected_output(dist_dir)
    if not expected.exists():
        print(f"Build finished but the expected output is missing: {expected}", file=sys.stderr)
        return 1
    if not _verify_bundle(expected):
        return 1
    print(f"Build completed: {expected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
