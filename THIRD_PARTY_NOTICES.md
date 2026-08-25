# Third-Party Notices

This file accompanies PCB Project Manager distributions. It is an inventory,
not legal advice. `pyproject.toml` pins PySide6/Shiboken6/Qt 6.10.3 and
PyInstaller 6.22.2. The Python version and platform runtime come from each
native build environment and are recorded in that artifact's
`BUILD_MANIFEST.json`.

## PCB Project Manager

Copyright (c) 2026 Nirva. Licensed under the MIT License; see `LICENSE`.

## Python

The packaged application contains the Python runtime and standard library.
Python is distributed under the Python Software Foundation License and the
historical licenses reproduced in `LICENSES/PYTHON.txt`.

Source: https://www.python.org/downloads/source/

## PySide6, Shiboken6, and Qt

The application uses PySide6, PySide6 Essentials, Shiboken6, and Qt 6.10.3.
The release bundle collects the Qt Core, DBus, GUI, and Widgets modules plus
the target operating system's required platform and style plugins. These
components are Copyright The Qt Company Ltd. and other contributors. The build
filters unused Qt Network, OpenGL, QML/Quick, SVG, image-format, icon-engine,
network-information, TLS, TUIO touch, and translation files. It also rejects
unused Qt Charts, Data Visualization, Graphs, PDF, Quick 3D, Quick Timeline,
Virtual Keyboard, and WebEngine files.

The community packages declare
`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`. This distribution uses them
under the GNU Lesser General Public License version 3. The complete LGPL-3.0
and incorporated GPL-3.0 license texts are in `LICENSES/LGPL-3.0.txt` and
`LICENSES/GPL-3.0.txt`.

The folder-mode build keeps Qt/PySide shared libraries as separate files.
Recipients may inspect and replace those libraries with interface-compatible
modified builds for debugging, subject to platform security controls. No
contractual term of PCB Project Manager forbids reverse engineering for that
purpose.

Sources and build instructions:

- PySide/Shiboken 6.10.3: https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.10.3
- Qt Base 6.10.3: https://code.qt.io/cgit/qt/qtbase.git/tag/?h=v6.10.3
- Qt release archives: https://download.qt.io/archive/qt/
- Qt 6.10 third-party components and license texts:
  https://doc.qt.io/qt-6.10/licenses-used-in-qt.html
- Qt licensing overview: https://www.qt.io/licensing/open-source-obligations

The links above identify upstream sources; by themselves they are not a
distribution-controlled corresponding-source offer. The locally built bundles
in this repository are for internal evaluation. Before conveying a bundle
outside the organization, the release owner must complete
`DISTRIBUTION_CHECKLIST.md`, including an exact binary inventory, all applicable
third-party attributions, and a compliant recipient-accessible source delivery
or written-offer process for the exact shipped Qt/PySide build.

Qt and related names are trademarks of The Qt Company Ltd. This application is
not endorsed by The Qt Company.

## PyInstaller bootloader and runtime files

The executable contains the PyInstaller bootloader. PyInstaller is licensed
under GPL-2.0-or-later with its Bootloader Exception, which permits linking or
embedding the bootloader in other programs and distributing the combination.
PyInstaller runtime hooks and utilities included in the bundle contain files
under the Apache License 2.0. The complete notices and license texts shipped by
PyInstaller are reproduced in `LICENSES/PYINSTALLER.txt`.

Source: https://github.com/pyinstaller/pyinstaller
