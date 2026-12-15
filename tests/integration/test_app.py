import numpy as np
import pytest
from PyQt6.QtCore import QObject, QPointF, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from stoner_image.app import MainWindow
from stoner_image.appearance import PreferencesDialog
from stoner_image.imaging import image_to_rgb, rgb_to_image


class FakeDevice:
    def description(self):
        return "Microscope camera"

    def id(self):
        return b"microscope"

    def isDefault(self):  # noqa: N802
        return True


class FakeCamera(QObject):
    devices_changed = pyqtSignal()
    frame_ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.running = False

    def devices(self):
        return [FakeDevice()]

    def start(self, _device):
        self.running = True

    def stop(self):
        self.running = False


@pytest.fixture
def window(qtbot, tmp_path):
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    widget = MainWindow(FakeCamera(), settings)
    qtbot.addWidget(widget)
    widget.show()
    return widget


def click_pixel(qtbot, window, x, y):
    QApplication.processEvents()
    scene = window.image._image.mapToScene(QPointF(x + 0.5, y + 0.5))
    position = window.image.mapFromScene(scene)
    qtbot.mouseClick(window.image.viewport(), Qt.MouseButton.LeftButton, pos=position)


def test_open_from_tree_and_edit_with_histogram_and_keyboard(qtbot, tmp_path, window):
    intensities = np.array([[70, 70, 85, 70, 70]], dtype=np.uint8)
    rgb = np.repeat(intensities[..., None], 3, axis=2)
    path = tmp_path / "film.png"
    assert rgb_to_image(rgb).save(str(path))
    window.sources.set_root(tmp_path)
    tree = window.sources.tree
    qtbot.waitUntil(lambda: window.sources.file_model.index(str(path)).isValid())
    index = window.sources.file_model.index(str(path))
    qtbot.mouseClick(
        tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualRect(index).center()
    )
    qtbot.waitUntil(lambda: window.measurement is not None)
    window.controls.scale.setValue(2)

    click_pixel(qtbot, window, 0, 0)
    qtbot.waitUntil(window.accept_action.isEnabled)
    assert "2 px in preview" in window.controls.preview.text()
    window.controls.brightness.setValue(30)
    assert window.measurement.values_at((0, 0)) == (70, 70, 70, 70)
    for region in window.histograms._ranges[:3]:
        region.setRegion((55, 90))
    qtbot.waitUntil(lambda: "5 px in preview" in window.controls.preview.text())
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "5 px"
    assert window.controls.area.text() == "1.25 µm²"

    click_pixel(qtbot, window, 4, 0)
    assert window.measurement.draft.seed == (0, 0)
    window.histograms._ranges[3].setRegion((70, 70))
    qtbot.waitUntil(lambda: "2 px in preview" in window.controls.preview.text())
    assert window.controls.pixels.text() == "5 px"
    qtbot.keyClick(window.image, Qt.Key.Key_Escape)
    assert window.measurement.draft is None
    assert window.controls.pixels.text() == "5 px"
    click_pixel(qtbot, window, 4, 0)
    qtbot.keyClick(window.image, Qt.Key.Key_Delete)
    assert window.controls.pixels.text() == "0 px"


def test_capture_freezes_preview_and_releases_camera(qtbot, window):
    qtbot.mouseClick(window.sources.live, Qt.MouseButton.LeftButton)
    assert window.camera.running
    assert not window.sources.capture.isEnabled()
    rgb = np.full((3, 5, 3), 44, dtype=np.uint8)
    window.camera.frame_ready.emit(rgb)
    assert window.sources.capture.isEnabled()
    click_pixel(qtbot, window, 1, 1)
    assert window.measurement is None

    qtbot.mouseClick(window.sources.capture, Qt.MouseButton.LeftButton)
    assert not window.camera.running
    window.camera.frame_ready.emit(np.zeros_like(rgb))
    click_pixel(qtbot, window, 1, 1)
    assert window.measurement.values_at((1, 1)) == (44, 44, 44, 44)
    qtbot.waitUntil(window.accept_action.isEnabled)
    qtbot.keyClick(window.image, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
    assert window.controls.pixels.text() == "15 px"


def test_appearance_updates_widgets_and_histograms_and_persists(
    qtbot, tmp_path, window
):
    role = QPalette.ColorRole.Window
    change_theme(qtbot, window, "light")
    qtbot.waitUntil(lambda: window.palette().color(role).name() == "#f5f5f5")
    light = window.palette().color(role)
    light_plot = window.histograms._plots.backgroundBrush().color()

    change_theme(qtbot, window, "dark")
    qtbot.waitUntil(
        lambda: window.palette().color(role).lightness() < light.lightness()
    )
    assert (
        window.histograms._plots.backgroundBrush().color().lightness()
        < light_plot.lightness()
    )
    change_theme(qtbot, window, "light", accept=False)
    window.close()
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    reopened = MainWindow(FakeCamera(), settings)
    qtbot.addWidget(reopened)
    reopened.show()
    change_theme(qtbot, reopened, "system", expected="dark")
    assert settings.value("appearance") == "system"


def change_theme(qtbot, window, mode, *, accept=True, expected=None):
    window.preferences_action.trigger()
    qtbot.waitUntil(
        lambda: isinstance(QApplication.activeModalWidget(), PreferencesDialog)
    )
    dialog = QApplication.activeModalWidget()
    if expected is not None:
        assert dialog.theme.currentData() == expected
    dialog.theme.setCurrentIndex(dialog.theme.findData(mode))
    buttons = dialog.findChild(QDialogButtonBox)
    button = (
        QDialogButtonBox.StandardButton.Ok
        if accept
        else QDialogButtonBox.StandardButton.Cancel
    )
    qtbot.mouseClick(buttons.button(button), Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: QApplication.activeModalWidget() is None)


def test_copy_with_overlay_and_paste_displayed_pixels(qtbot, window):
    clipboard = QApplication.clipboard()
    clipboard.setText("Text is not an image")
    assert not window.paste_action.isEnabled()
    rgb = np.array([[[40, 40, 40], [100, 100, 100]]], dtype=np.uint8)
    window._set_still(rgb, "Film")
    window.controls.brightness.setValue(10)
    click_pixel(qtbot, window, 0, 0)
    qtbot.waitUntil(window.copy_overlay_action.isEnabled)

    qtbot.keyClick(window.image, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    plain = image_to_rgb(clipboard.image())
    assert np.array_equal(plain, rgb + 25)

    modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    qtbot.keyClick(window.image, Qt.Key.Key_C, modifiers)
    overlay = image_to_rgb(clipboard.image())
    assert overlay.tolist() == [[[180, 137, 62], [125, 125, 125]]]

    qtbot.keyClick(window.image, Qt.Key.Key_Escape)
    qtbot.keyClick(window.image, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert window.source_caption.text().startswith("Clipboard image")
    assert np.array_equal(window.measurement.rgb, overlay)
    assert window.controls.brightness.value() == 0
    assert window.measurement.pixel_count == 0
    clipboard.clear()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
