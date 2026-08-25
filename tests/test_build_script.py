from __future__ import annotations

import json

import pytest

from scripts import build


@pytest.mark.parametrize(
    ("component_path", "expected_label"),
    [
        ("_internal/PySide6/Qt6/lib/Qt6Charts.dll", "Qt Charts"),
        ("lib/libQt6DataVisualization.so.6", "Qt Data Visualization"),
        ("PySide6/Qt/lib/Qt6Graphs.so", "Qt Graphs"),
        ("Frameworks/QtPdf.framework/QtPdf", "Qt PDF"),
        ("plugins/imageformats/libqpdf.dylib", "Qt PDF image plugin"),
        ("qml/QtQuick3D/qtquick3dplugin.dll", "Qt Quick 3D"),
        ("qml/QtQuick/Timeline/libqtquicktimelineplugin.so", "Qt Quick Timeline"),
        ("plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll", "Qt Virtual Keyboard"),
        ("lib/libQt6WebEngineCore.so.6", "Qt WebEngine / Chromium"),
        ("Frameworks/QtQml.framework/QtQml", "Qt QML"),
        ("lib/libQt6Quick.so.6", "Qt Quick"),
        ("_internal/PySide6/Qt6OpenGL.dll", "Qt OpenGL module"),
        ("Frameworks/QtSvg.framework/QtSvg", "Qt SVG module"),
        ("lib/libQt6Network.so.6", "Qt Network module"),
        (r"PySide6\Qt\plugins\imageformats\qjpeg.dll", "Qt image-format plugins"),
        ("PySide6/Qt/plugins/iconengines/libqsvgicon.so", "Qt icon-engine plugins"),
        (
            "PySide6/Qt/plugins/networkinformation/libqglib.so",
            "Qt network-information plugins",
        ),
        ("PySide6/Qt/plugins/tls/qopensslbackend.dll", "Qt TLS plugins"),
        ("plugins/generic/libqtuiotouchplugin.dylib", "Qt TUIO touch plugin"),
        ("PySide6/Qt/translations/qtbase_zh_CN.qm", "Qt translations"),
    ],
)
def test_forbidden_component_detection_is_cross_platform(
    component_path: str,
    expected_label: str,
) -> None:
    labels = build._forbidden_component_labels(component_path)

    assert any(label.startswith(expected_label) for label in labels)


@pytest.mark.parametrize(
    "component_path",
    [
        "Frameworks/QtCore.framework/QtCore",
        "_internal/PySide6/Qt6Widgets.dll",
        "lib/libQt6DBus.so.6",
        "plugins/platforms/libqxcb.so",
    ],
)
def test_allowed_qt_components_do_not_match_filter(component_path: str) -> None:
    assert build._forbidden_component_labels(component_path) == []


def test_build_manifest_records_the_actual_runtime(tmp_path) -> None:
    manifest_path = build._write_build_manifest(tmp_path)

    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert payload["artifact_scope"] == "internal-evaluation"
    assert payload["python_version"]
    assert payload["machine"]
    assert payload["pyside6_version"] == "6.10.3"
    assert payload["pyinstaller_version"] == "6.22.2"
    assert payload["qt_bundle_policy"] == ["Core", "DBus", "Gui", "Widgets"]
    assert payload["external_distribution_checklist_required"] is True
