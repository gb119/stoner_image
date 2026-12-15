import numpy as np
import pytest
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from stoner_image.app import MainWindow
from stoner_image.appearance import PreferencesDialog
from stoner_image.imaging import image_to_rgb, rgb_to_image
from stoner_image.panels import LinearCalibrationDialog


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


def pixel_position(window, x, y):
    QApplication.processEvents()
    scene = window.image._image.mapToScene(QPointF(x + 0.5, y + 0.5))
    return window.image.mapFromScene(scene)


def click_pixel(qtbot, window, x, y):
    qtbot.mouseClick(
        window.image.viewport(),
        Qt.MouseButton.LeftButton,
        pos=pixel_position(window, x, y),
    )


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
    window.controls.scale.setValue(20_000)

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
    assert window.controls.area.text() == "1.25e-08 cm²"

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


@pytest.mark.parametrize("keypad", [False, True])
def test_accept_exclusion_shows_distinct_overlay_and_can_be_reclassified(
    qtbot, window, keypad
):
    rgb = np.full((3, 6, 3), 140, dtype=np.uint8)
    rgb[:, :2] = 70
    rgb[:, 2:4] = 110
    window._set_still(rgb, "Film")
    window.controls.scale.setValue(100)
    click_pixel(qtbot, window, 2, 1)
    assert window.exclude_action.isEnabled()
    key = Qt.Key.Key_Enter if keypad else Qt.Key.Key_Return
    modifiers = Qt.KeyboardModifier.ShiftModifier
    if keypad:
        modifiers |= Qt.KeyboardModifier.KeypadModifier
    qtbot.keyClick(window.image, key, modifiers)

    assert window.measurement.draft is None
    assert window.controls.pixels.text() == "0 px"
    assert window.controls.area.text() == "0 cm²"
    excluded_colour = window.image._overlay.image[1, 2].copy()
    assert excluded_colour[3] > 0

    click_pixel(qtbot, window, 0, 1)
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "6 px"
    assert window.controls.area.text() == "0.0006 cm²"
    included_colour = window.image._overlay.image[1, 0].copy()
    assert not np.array_equal(included_colour, excluded_colour)
    np.testing.assert_array_equal(window.image._overlay.image[1, 2], excluded_colour)

    click_pixel(qtbot, window, 2, 1)
    assert "6 px in preview" in window.controls.preview.text()
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "12 px"
    assert window.controls.area.text() == "0.0012 cm²"
    np.testing.assert_array_equal(window.image._overlay.image[1, 2], included_colour)


def test_capture_freezes_preview_and_releases_camera(qtbot, window):
    assert not window.calibrate_action.isEnabled()
    qtbot.mouseClick(window.sources.live, Qt.MouseButton.LeftButton)
    assert window.camera.running
    assert not window.sources.capture.isEnabled()
    rgb = np.full((3, 5, 3), 44, dtype=np.uint8)
    window.camera.frame_ready.emit(rgb)
    assert window.sources.capture.isEnabled()
    assert not window.calibrate_action.isEnabled()
    click_pixel(qtbot, window, 1, 1)
    assert window.measurement is None

    qtbot.mouseClick(window.sources.capture, Qt.MouseButton.LeftButton)
    assert not window.camera.running
    assert window.calibrate_action.isEnabled()
    window.camera.frame_ready.emit(np.zeros_like(rgb))
    click_pixel(qtbot, window, 1, 1)
    assert window.measurement.values_at((1, 1)) == (44, 44, 44, 44)
    qtbot.waitUntil(window.accept_action.isEnabled)
    qtbot.keyClick(window.image, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
    assert window.controls.pixels.text() == "15 px"


@pytest.mark.parametrize("length_text", ["0.5", "1.0", "0.0000025"])
def test_calibrate_from_diagonal_feature_updates_scale_and_accepted_area(
    qtbot, window, length_text
):
    known_length = float(length_text)
    rgb = np.full((12, 16, 3), 20, dtype=np.uint8)
    rgb[8:10, 8:10] = 100
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 8, 8)
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "4 px"

    # The line tool takes precedence over ROI mode and works across a zoom.
    tools = window.controls.selection_tool
    tools.setCurrentIndex(tools.findData("ellipse"))
    window.calibrate_action.trigger()
    qtbot.mouseMove(window.image.viewport(), pos=pixel_position(window, 1, 1))
    click_pixel(qtbot, window, 1, 1)
    assert QApplication.activeModalWidget() is None
    window.image._view.setRange(xRange=(0, 15), yRange=(0, 10), padding=0)
    end = pixel_position(window, 13, 6)
    qtbot.mouseMove(window.image.viewport(), pos=end)
    line = window.image._calibration_line
    assert line.isVisible()
    assert line.line().length() == pytest.approx(13.0, abs=0.04)
    qtbot.mouseClick(window.image.viewport(), Qt.MouseButton.LeftButton, pos=end)

    qtbot.waitUntil(
        lambda: isinstance(QApplication.activeModalWidget(), LinearCalibrationDialog)
    )
    dialog = QApplication.activeModalWidget()
    assert dialog.length.suffix() == " cm"
    ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert not ok.isEnabled()
    dialog.length.setValue(0.0000000001)
    assert not ok.isEnabled()
    entry = dialog.length.lineEdit()
    digits = length_text.replace(".", dialog.length.locale().decimalPoint())
    qtbot.keyClick(entry, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClicks(entry, digits)
    assert dialog.length.value() == pytest.approx(known_length)
    assert ok.isEnabled()
    qtbot.mouseClick(ok, Qt.MouseButton.LeftButton)

    scale = window.controls.scale.value()
    assert window.controls.scale.suffix() == " px/cm"
    assert scale == pytest.approx(13 / known_length, rel=0.004)
    assert window.controls.area.text() == f"{4 / scale**2:,.6g} cm²"
    assert window.measurement.draft is None
    assert tools.currentData() == "ellipse"
    assert not line.isVisible()


def test_cancel_linear_calibration_preserves_scale_and_draft(qtbot, window):
    window._set_still(np.full((8, 8, 3), 90, dtype=np.uint8), "Film")
    window.controls.scale.setValue(4)
    click_pixel(qtbot, window, 2, 2)
    draft = window.measurement.draft
    window.calibrate_action.trigger()
    click_pixel(qtbot, window, 3, 3)
    click_pixel(qtbot, window, 3, 3)
    assert QApplication.activeModalWidget() is None
    qtbot.keyClick(window.image, Qt.Key.Key_Escape)
    assert window.calibrate_action.isEnabled()
    assert not window.image._calibration_line.isVisible()
    assert window.measurement.draft is draft
    assert window.controls.scale.value() == 4

    window.calibrate_action.trigger()
    click_pixel(qtbot, window, 2, 2)
    click_pixel(qtbot, window, 6, 6)
    qtbot.waitUntil(
        lambda: isinstance(QApplication.activeModalWidget(), LinearCalibrationDialog)
    )
    dialog = QApplication.activeModalWidget()
    dialog.length.setValue(3)
    qtbot.mouseClick(
        dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel),
        Qt.MouseButton.LeftButton,
    )
    assert window.controls.scale.value() == 4
    assert window.measurement.draft is draft
    assert window.accept_action.isEnabled()
    assert not window.image._calibration_line.isVisible()


@pytest.mark.parametrize(("tool", "sample_size"), [("rectangle", 25), ("ellipse", 21)])
def test_drag_roi_sets_histogram_ranges_and_accepts_connected_film(
    qtbot, window, tool, sample_size
):
    rgb = np.full((11, 11, 3), 20, dtype=np.uint8)
    rgb[1:10, 1:10] = (70, 95, 130)
    window._set_still(rgb, "Film")
    tools = window.controls.selection_tool
    tools.setCurrentIndex(tools.findData(tool))
    start = pixel_position(window, 7, 7)
    end = pixel_position(window, 3, 3)
    viewport = window.image.viewport()
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(viewport, pos=end)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)

    qtbot.waitUntil(window.accept_action.isEnabled)
    assert window.measurement.draft.seed == (5, 5)
    assert window.histograms.bounds()[:3] == ((70, 70), (95, 95), (130, 130))
    assert window.histograms._curves[0].yData.sum() == sample_size
    assert "81 px in preview" in window.controls.preview.text()
    assert not window.image._roi_outline.path().isEmpty()
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "81 px"
    assert window.histograms._curves[0].yData.sum() == 121
    assert window.image._roi_outline.path().isEmpty()


@pytest.mark.parametrize(("close_with_key", "excluded"), [(True, False), (False, True)])
def test_closing_polygon_only_previews_pixels_until_accepted(
    qtbot, window, close_with_key, excluded
):
    rgb = np.full((8, 10, 3), 60, dtype=np.uint8)
    rgb[3, 3] = (20, 200, 140)
    window._set_still(rgb, "Film")
    tools = window.controls.selection_tool
    tools.setCurrentIndex(tools.findData("polygon"))
    vertices = [(1.5, 1.5), (6.5, 1.5), (6.5, 4.5), (1.5, 4.5)]
    for vertex in vertices:
        click_pixel(qtbot, window, *vertex)

    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.image.drawing_polygon
    assert window.measurement.draft is None
    if close_with_key:
        qtbot.keyClick(window.image, Qt.Key.Key_C)
    else:
        click_pixel(qtbot, window, *vertices[0])

    assert not window.image.drawing_polygon
    assert not window.measurement.regions
    expected = np.zeros(rgb.shape[:2], dtype=bool)
    expected[2:5, 2:7] = True
    np.testing.assert_array_equal(window.measurement.draft.mask, expected)
    assert window.controls.pixels.text() == "0 px"
    assert window.accept_action.isEnabled()
    assert window.exclude_action.isEnabled()
    assert not window.dilate_action.isEnabled()
    assert not window.erode_action.isEnabled()
    assert not window.histograms._ranges[0].isVisible()

    modifiers = (
        Qt.KeyboardModifier.ShiftModifier
        if excluded
        else Qt.KeyboardModifier.NoModifier
    )
    qtbot.keyClick(window.image, Qt.Key.Key_Return, modifiers)
    assert window.measurement.draft is None
    assert window.measurement.regions[1].excluded is excluded
    np.testing.assert_array_equal(window.measurement.owners != 0, expected)
    assert window.controls.pixels.text() == ("0 px" if excluded else "15 px")


def test_histogram_cursor_distinguishes_moving_and_resizing_a_band(qtbot, window):
    window._set_still(np.full((5, 5, 3), 100, dtype=np.uint8), "Film")
    click_pixel(qtbot, window, 2, 2)
    plots = window.histograms._plots
    viewport = plots.viewport()
    band = window.histograms._ranges[0]
    band.setRegion((60, 160))
    QApplication.processEvents()

    def check_cursor(intensity, expected, *, offset=0):
        point = QPointF(intensity, band.boundingRect().center().y())
        position = plots.mapFromScene(band.mapToScene(point)) + QPoint(offset, 0)
        qtbot.mouseMove(viewport, pos=position)
        qtbot.waitUntil(lambda: viewport.cursor().shape() == expected)

    check_cursor(100, Qt.CursorShape.OpenHandCursor)
    check_cursor(60, Qt.CursorShape.SizeHorCursor)
    check_cursor(100, Qt.CursorShape.OpenHandCursor)
    check_cursor(60, Qt.CursorShape.SizeHorCursor, offset=-2)
    check_cursor(100, Qt.CursorShape.OpenHandCursor)
    check_cursor(160, Qt.CursorShape.SizeHorCursor)
    check_cursor(200, Qt.CursorShape.ArrowCursor)
    check_cursor(100, Qt.CursorShape.OpenHandCursor)
    QApplication.sendEvent(viewport, QEvent(QEvent.Type.Leave))
    assert viewport.cursor().shape() == Qt.CursorShape.ArrowCursor
    check_cursor(200, Qt.CursorShape.ArrowCursor)
    band.setRegion((100, 100))
    check_cursor(100, Qt.CursorShape.SizeHorCursor)
    window.cancel_action.trigger()
    assert viewport.cursor().shape() == Qt.CursorShape.ArrowCursor


@pytest.mark.parametrize("keypad", [False, True])
def test_morphology_shortcuts_close_a_hole_before_accepting(qtbot, window, keypad):
    rgb = np.full((9, 9, 3), 20, dtype=np.uint8)
    rgb[2:7, 2:7] = 100
    rgb[4, 4] = 20
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 3, 3)
    assert "24 px in preview" in window.controls.preview.text()

    plus_modifier = (
        Qt.KeyboardModifier.KeypadModifier
        if keypad
        else Qt.KeyboardModifier.ShiftModifier
    )
    minus_modifier = (
        Qt.KeyboardModifier.KeypadModifier if keypad else Qt.KeyboardModifier.NoModifier
    )
    qtbot.keyClick(window.image, Qt.Key.Key_Plus, plus_modifier)
    assert "45 px in preview" in window.controls.preview.text()
    qtbot.keyClick(window.image, Qt.Key.Key_Minus, minus_modifier)
    assert window.controls.pixels.text() == "0 px"
    expected = np.zeros((9, 9), dtype=bool)
    expected[2:7, 2:7] = True
    np.testing.assert_array_equal(window.measurement.draft.mask, expected)

    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "25 px"
    assert not window.dilate_action.isEnabled()
    assert not window.erode_action.isEnabled()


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
