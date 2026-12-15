import numpy as np
import pytest
from PyQt6.QtCore import QObject, QPointF, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication

from stoner_image.app import MainWindow
from stoner_image.imaging import rgb_to_image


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
def window(qtbot):
    widget = MainWindow(FakeCamera())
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


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
