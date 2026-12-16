"""Test appearance and measurement preferences through the application window."""

from unittest.mock import Mock

import numpy as np

import pytest
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QFont, QPalette
from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QMenu

from stoner_image import app
from stoner_image.app import MainWindow
from stoner_image.appearance import PreferencesDialog
from stoner_image.panels import LinearCalibrationDialog


def test_appearance_updates_widgets_and_histograms_and_persists(
    qtbot, tmp_path, window, managed_qt_widget, camera_factory
):
    """Verify that theme changes recolour the window and persist after closing."""
    role = QPalette.ColorRole.Window
    change_theme(qtbot, window, "light")
    assert not QApplication.testAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    qtbot.waitUntil(lambda: window.palette().color(role).name() == "#f5f5f5")
    light = window.palette().color(role)
    light_plot = window.histograms._plots.backgroundBrush().color()
    tools = (window.controls.add_dimension, window.controls.add_scale_bar, window.controls.remove_annotation)
    light_icons = [tool.icon().pixmap(tool.iconSize()).toImage() for tool in tools]

    change_theme(qtbot, window, "dark")
    assert not QApplication.testAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    qtbot.waitUntil(lambda: window.palette().color(role).lightness() < light.lightness())
    assert window.histograms._plots.backgroundBrush().color().lightness() < light_plot.lightness()
    assert all(
        tool.icon().pixmap(tool.iconSize()).toImage() != light_icon
        for tool, light_icon in zip(tools, light_icons, strict=True)
    )
    change_theme(qtbot, window, "light", accept=False)
    window.close()
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    reopened = managed_qt_widget(MainWindow(camera_factory(), settings))
    reopened.show()
    change_theme(qtbot, reopened, "system", expected="dark")
    assert settings.value("appearance") == "system"


def test_font_size_is_saved_and_applied_at_startup(
    qtbot, tmp_path, window, qapp, monkeypatch, managed_qt_widget, camera_factory
):
    """Verify that an accepted font size takes effect at the next launch."""
    original_font = qapp.font()
    original_menu_fonts = {name: qapp.font(name) for name in ("QMenuBar", "QMenu")}
    original_icon = qapp.windowIcon()
    new_size = 18 if original_font.pointSize() != 18 else 22
    dialog = open_preferences(qtbot, window)
    assert dialog.font_size.currentText() == "System default"
    dialog.font_size.setCurrentIndex(dialog.font_size.findData(new_size))
    dialog.accept()
    assert window.source_caption.font() == original_font

    dialog = open_preferences(qtbot, window)
    assert dialog.font_size.currentData() == new_size
    dialog.font_size.setCurrentIndex(0)
    dialog.reject()
    window.close()

    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(app, "QSettings", lambda *_: settings)
    monkeypatch.setattr(app, "CameraFeed", lambda _parent: camera_factory())
    monkeypatch.setattr(app, "QApplication", Mock(wraps=QApplication, return_value=qapp))

    def construct_with_platform_menu_fonts(*, settings):
        """Simulate a platform with separate defaults for menu typography."""
        for name, original in original_menu_fonts.items():
            font = QFont(original)
            font.setPointSize(10)
            qapp.setFont(font, name)
        return MainWindow(settings=settings)

    monkeypatch.setattr(app, "MainWindow", construct_with_platform_menu_fonts)

    def check_started_window():
        """Read the font from the window created by the normal entry point."""
        qapp.processEvents()
        started = qapp.activeWindow()
        assert isinstance(started, MainWindow)
        managed_qt_widget(started)
        assert started.source_caption.font().pointSize() == new_size
        menu_bar = started.menuBar()
        assert menu_bar.font().pointSize() == new_size
        menus = menu_bar.findChildren(QMenu)
        assert menus and all(menu.font().pointSize() == new_size for menu in menus)
        change_theme(qtbot, started, "dark")
        assert menu_bar.font().pointSize() == new_size
        assert all(menu.font().pointSize() == new_size for menu in menu_bar.findChildren(QMenu))
        assert {16, 32, 256} <= {size.width() for size in started.windowIcon().availableSizes()}
        started.close()
        return 0

    monkeypatch.setattr(qapp, "exec", check_started_window)
    try:
        assert app.main([]) == 0
    finally:
        qapp.setFont(original_font)
        for name, font in original_menu_fonts.items():
            qapp.setFont(font, name)
        qapp.setWindowIcon(original_icon)


def test_length_unit_converts_calibration_and_persists(qtbot, tmp_path, window, managed_qt_widget, camera_factory):
    """Apply each unit without changing the physical scale or included pixels."""
    window._set_still(np.full((2, 2, 3), 90, dtype=np.uint8), "Film")
    window._select_pixel(0, 0)
    window.accept_action.trigger()
    scale = window.controls.scale
    scale.setValue(2)
    assert window.controls.area.text() == "1 cm²"

    for symbol, expected_scale, expected_area in (
        ("µm", 0.0002, "1e+08 µm²"),
        ("mm", 0.2, "100 mm²"),
        ("m", 200, "0.0001 m²"),
        ("cm", 2, "1 cm²"),
        ("km", 200_000, "1e-10 km²"),
    ):
        dialog = open_preferences(qtbot, window)
        dialog.length_unit.setCurrentIndex(dialog.length_unit.findData(symbol))
        dialog.accept()
        assert scale.suffix() == f" px/{symbol}"
        assert scale.value() == pytest.approx(expected_scale)
        assert window.controls.area.text() == expected_area
        assert window.controls.pixels.text() == "4 px"

    dialog = open_preferences(qtbot, window)
    dialog.length_unit.setCurrentIndex(dialog.length_unit.findData("mm"))
    dialog.reject()
    window.close()

    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    reopened = managed_qt_widget(MainWindow(camera_factory(), settings))
    reopened.show()
    reopened._set_still(np.full((2, 2, 3), 90, dtype=np.uint8), "Film")
    assert reopened.controls.scale.suffix() == " px/km"
    assert reopened.controls.area.text() == "Set a scale to calculate area"

    reopened.calibrate_action.trigger()
    reopened.image.calibration_line_measured.emit(10)
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), LinearCalibrationDialog))
    dialog = QApplication.activeModalWidget()
    assert dialog.length.suffix() == " km"
    entry = dialog.length.lineEdit()
    qtbot.keyClick(entry, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClicks(entry, "0.000005".replace(".", dialog.length.locale().decimalPoint()))
    ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert ok.isEnabled()
    qtbot.mouseClick(ok, Qt.MouseButton.LeftButton)
    assert reopened.controls.scale.value() == pytest.approx(2_000_000)
    assert reopened.statusBar().currentMessage() == "Scale set to 2e+06 px/km."


def open_preferences(qtbot, window):
    """Open preferences and wait for the modal editor.

    Args:
        qtbot (QtBot):
            Test driver used to wait for the dialog.
        window (MainWindow):
            Application window owning the preferences action.

    Returns:
        (PreferencesDialog):
            The active preferences dialog.
    """
    window.preferences_action.trigger()
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), PreferencesDialog))
    return QApplication.activeModalWidget()


def change_theme(qtbot, window, mode, *, accept=True, expected=None):
    """Select a theme and accept or cancel the preference change.

    Args:
        qtbot (QtBot):
            Test driver used to activate the dialog buttons.
        window (MainWindow):
            Application window owning the preferences action.
        mode (str):
            Theme identifier to select.

    Keyword Parameters:
        accept (bool):
            Whether to accept the selected theme.
        expected (str | None):
            Initial theme identifier to verify, if supplied.
    """
    dialog = open_preferences(qtbot, window)
    if expected is not None:
        assert dialog.theme.currentData() == expected
    dialog.theme.setCurrentIndex(dialog.theme.findData(mode))
    buttons = dialog.findChild(QDialogButtonBox)
    button = QDialogButtonBox.StandardButton.Ok if accept else QDialogButtonBox.StandardButton.Cancel
    qtbot.mouseClick(buttons.button(button), Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: QApplication.activeModalWidget() is None)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
