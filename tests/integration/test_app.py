"""Exercise image acquisition, selection and adjustment workflows."""

from unittest.mock import Mock

import numpy as np

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication, QComboBox, QDialogButtonBox, QSplitter, QToolButton

from stoner_image import app
from stoner_image.imaging import image_to_rgb, rgb_to_image
from stoner_image.panels import LinearCalibrationDialog
from stoner_image.units import LENGTH_UNITS


def pixel_position(window, x, y):
    """Locate an image pixel in the viewport.

    Args:
        window (MainWindow):
            Application window displaying the test image.
        x (int):
            Image column.
        y (int):
            Image row.

    Returns:
        (QPoint):
            Viewport position of the pixel centre.
    """
    QApplication.processEvents()
    scene = window.image._image.mapToScene(QPointF(x + 0.5, y + 0.5))
    return window.image.mapFromScene(scene)


def click_pixel(qtbot, window, x, y):
    """Send a mouse click at the centre of an image pixel.

    Args:
        qtbot (QtBot):
            Test driver used to send the click.
        window (MainWindow):
            Application window displaying the test image.
        x (int):
            Image column.
        y (int):
            Image row.
    """
    qtbot.mouseClick(
        window.image.viewport(),
        Qt.MouseButton.LeftButton,
        pos=pixel_position(window, x, y),
    )


def test_open_from_tree_and_edit_with_histogram_and_keyboard(qtbot, tmp_path, window):
    """Open a saved image and edit a committed region with the keyboard."""
    intensities = np.array([[70, 70, 85, 70, 70]], dtype=np.uint8)
    rgb = np.repeat(intensities[..., None], 3, axis=2)
    path = tmp_path / "film.png"
    assert rgb_to_image(rgb).save(str(path))
    window.sources.set_root(tmp_path)
    tree = window.sources.tree
    qtbot.waitUntil(lambda: window.sources.file_model.index(str(path)).isValid())
    index = window.sources.file_model.index(str(path))
    qtbot.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=tree.visualRect(index).center())
    qtbot.waitUntil(lambda: window.measurement is not None)
    window.controls.scale.setValue(20_000)

    click_pixel(qtbot, window, 0, 0)
    qtbot.waitUntil(window.accept_action.isEnabled)
    assert "2 px in preview" in window.controls.preview.text()
    window.controls.brightness.setValue(30)
    assert window.measurement.values_at((0, 0)) == (146, 146, 146, 146)
    assert not window.accept_action.isEnabled()
    for region in window.histograms._ranges[:3]:
        region.setRegion((130, 165))
    qtbot.waitUntil(lambda: "5 px in preview" in window.controls.preview.text())
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "5 px"
    assert window.controls.area.text() == "1.25e-08 cm²"

    click_pixel(qtbot, window, 4, 0)
    assert window.measurement.draft.seed == (0, 0)
    window.histograms._ranges[3].setRegion((146, 146))
    qtbot.waitUntil(lambda: "2 px in preview" in window.controls.preview.text())
    assert window.controls.pixels.text() == "5 px"
    qtbot.keyClick(window.image, Qt.Key.Key_Escape)
    assert window.measurement.draft is None
    assert window.controls.pixels.text() == "5 px"
    click_pixel(qtbot, window, 4, 0)
    qtbot.keyClick(window.image, Qt.Key.Key_Delete)
    assert window.controls.pixels.text() == "0 px"


@pytest.mark.parametrize("keypad", [False, True])
def test_accept_exclusion_shows_distinct_overlay_and_can_be_reclassified(qtbot, window, keypad):
    """Check the overlay and measured area when an exclusion is reclassified."""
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
    """Keep the displayed frame for measurement after the camera stops."""
    assert not window.calibrate_action.isEnabled()
    qtbot.mouseClick(window.sources.live, Qt.MouseButton.LeftButton)
    assert window.camera.running
    assert not window.sources.capture.isEnabled()
    window.controls.brightness.setValue(10)
    rgb = np.full((3, 5, 3), 44, dtype=np.uint8)
    window.camera.frame_ready.emit(rgb)
    live_pixels = window.image.displayed_pixels().copy()
    assert np.all(live_pixels == 69)
    assert window.histograms._curves[0].yData[69] == 15
    assert window.sources.capture.isEnabled()
    assert not window.calibrate_action.isEnabled()
    click_pixel(qtbot, window, 1, 1)
    assert window.measurement is None

    qtbot.mouseClick(window.sources.capture, Qt.MouseButton.LeftButton)
    assert not window.camera.running
    assert window.calibrate_action.isEnabled()
    window.camera.frame_ready.emit(np.zeros_like(rgb))
    click_pixel(qtbot, window, 1, 1)
    np.testing.assert_array_equal(window.measurement.rgb, live_pixels)
    assert window.measurement.values_at((1, 1)) == (69, 69, 69, 69)
    qtbot.waitUntil(window.accept_action.isEnabled)
    qtbot.keyClick(window.image, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
    assert window.controls.pixels.text() == "15 px"


@pytest.mark.parametrize("length_text", ["0.5", "1.0", "0.0000025"])
def test_calibrate_from_diagonal_feature_updates_scale_and_accepted_area(qtbot, window, length_text):
    """Set the image scale and area from a measured diagonal feature."""
    known_length = float(length_text)
    rgb = np.full((12, 16, 3), 20, dtype=np.uint8)
    rgb[8:10, 8:10] = 100
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 8, 8)
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "4 px"

    # The line tool takes precedence over ROI mode and works across a zoom.
    tools = window.controls.selection_tool
    qtbot.mouseClick(tools.findChild(QToolButton, "ellipse"), Qt.MouseButton.LeftButton)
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

    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), LinearCalibrationDialog))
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
    assert tools.current_tool == "ellipse"
    assert not line.isVisible()


def test_cancel_linear_calibration_preserves_scale_and_draft(qtbot, window):
    """Keep the scale and trial when the calibration dialog is cancelled."""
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
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), LinearCalibrationDialog))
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
def test_drag_roi_sets_histogram_ranges_and_accepts_connected_film(qtbot, window, tool, sample_size):
    """Use a drawn region to sample and accept a connected film area."""
    rgb = np.full((11, 11, 3), 20, dtype=np.uint8)
    rgb[1:10, 1:10] = (70, 95, 130)
    window._set_still(rgb, "Film")
    tools = window.controls.selection_tool
    qtbot.mouseClick(tools.findChild(QToolButton, tool), Qt.MouseButton.LeftButton)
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
    window.controls.brightness.setValue(10)
    roi_counts = window.histograms._curves[0].yData
    assert (roi_counts[70], roi_counts[95], roi_counts.sum()) == (
        0,
        sample_size,
        sample_size,
    )
    assert not window.accept_action.isEnabled()
    qtbot.mouseClick(window.controls.reset_display_button, Qt.MouseButton.LeftButton)
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.controls.pixels.text() == "81 px"
    assert window.histograms._curves[0].yData.sum() == 121
    assert window.image._roi_outline.path().isEmpty()


@pytest.mark.parametrize(("close_with_key", "excluded"), [(True, False), (False, True)])
def test_closing_polygon_only_previews_pixels_until_accepted(qtbot, window, close_with_key, excluded):
    """Keep a closed polygon as a trial until it is committed."""
    rgb = np.full((8, 10, 3), 60, dtype=np.uint8)
    rgb[3, 3] = (20, 200, 140)
    window._set_still(rgb, "Film")
    tools = window.controls.selection_tool
    qtbot.mouseClick(tools.findChild(QToolButton, "polygon"), Qt.MouseButton.LeftButton)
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

    modifiers = Qt.KeyboardModifier.ShiftModifier if excluded else Qt.KeyboardModifier.NoModifier
    qtbot.keyClick(window.image, Qt.Key.Key_Return, modifiers)
    assert window.measurement.draft is None
    assert window.measurement.regions[1].excluded is excluded
    np.testing.assert_array_equal(window.measurement.owners != 0, expected)
    assert window.controls.pixels.text() == ("0 px" if excluded else "15 px")


def test_log_histograms_draw_single_pixel_bins_and_leave_empty_bins_as_gaps(window):
    """Show isolated counts and leave gaps at empty histogram bins."""
    intensities = np.repeat(np.array([0, 80, 160, 255], dtype=np.uint8), [10, 1, 100, 1000])
    rgb = np.repeat(intensities.reshape(11, 101, 1), 3, axis=2)
    window._set_still(rgb, "Film")

    for curve in window.histograms._curves:
        edges, heights = curve.getData()
        np.testing.assert_array_equal(edges, np.arange(257) - 0.5)
        np.testing.assert_allclose(heights[[0, 80, 160, 255]], [1, 0, 2, 3])
        assert np.isnan(heights[79:82:2]).all()
        assert curve.getOriginalDataset()[1][80] == 1

        path = curve.curve.getPath()
        points = [path.elementAt(index) for index in range(path.elementCount())]
        assert any(
            start.x == 79.5 and end.x == 80.5 and start.y == end.y == 0 and end.isLineTo()
            for start, end in zip(points[:-1], points[1:], strict=True)
        )


def test_histogram_cursor_distinguishes_moving_and_resizing_a_band(qtbot, window):
    """Distinguish the draggable histogram band from its resizable edges."""
    window._set_still(np.full((5, 5, 3), 100, dtype=np.uint8), "Film")
    click_pixel(qtbot, window, 2, 2)
    plots = window.histograms._plots
    viewport = plots.viewport()
    band = window.histograms._ranges[0]
    band.setRegion((60, 160))
    QApplication.processEvents()

    def check_cursor(intensity, expected, *, offset=0):
        """Check the cursor at a specified point on the histogram."""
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


def test_histogram_channel_buttons_switch_controls_on_a_shared_plot(qtbot, window):
    """Allow one editable band or four dimmed bands with mouse editing disabled."""
    window._set_still(np.full((5, 5, 3), [80, 120, 160], dtype=np.uint8), "Film")
    histogram = window.histograms
    readout = histogram._range_readout
    assert not readout.isVisible()
    QApplication.processEvents()
    image_size = window.image.size()
    image_range = window.image._view.viewRange()
    plot_size = histogram._plots.size()
    click_pixel(qtbot, window, 2, 2)
    QApplication.processEvents()
    assert readout.isVisible()
    assert "R 68–92 (25 levels)" in readout.toPlainText().replace("\u00a0", " ")
    plot_area = histogram._plot.getViewBox().sceneBoundingRect()
    readout_area = readout.sceneBoundingRect()
    assert plot_area.contains(readout_area)
    assert plot_area.bottom() - readout_area.bottom() < 8
    assert window.image.size() == image_size
    assert window.image._view.viewRange() == image_range
    assert histogram._plots.size() == plot_size
    assert histogram._plot.listDataItems() == histogram._curves

    red, _, _, grey = histogram._ranges
    assert all(band.isVisible() for band in histogram._ranges)
    assert red.movable and not grey.movable
    assert red.brush.color().alpha() > grey.brush.color().alpha()
    qtbot.mouseClick(histogram._channel_buttons.button(3), Qt.MouseButton.LeftButton)
    assert grey.isVisible() and histogram._markers[3].isVisible()
    assert red.isVisible() and not histogram._markers[0].isVisible()
    assert grey.movable and not red.movable and not any(line.movable for line in red.lines)
    assert grey.zValue() > red.zValue()
    assert grey.brush.color().alpha() > red.brush.color().alpha()
    grey.setRegion((110, 130))
    assert "K 110–130 (21 levels)" in readout.toPlainText().replace("\u00a0", " ")
    qtbot.waitUntil(lambda: window.measurement.draft.bounds[3] == (110, 130))
    assert window.measurement.draft.bounds[0] == (68, 92)
    assert all(curve.isVisible() for curve in histogram._curves)

    qtbot.mouseClick(histogram._channel_buttons.button(3), Qt.MouseButton.LeftButton)
    assert all(not button.isChecked() for button in histogram._channel_buttons.buttons())
    assert all(band.isVisible() and not band.movable for band in histogram._ranges)
    assert not any(line.movable for band in histogram._ranges for line in band.lines)
    assert not any(marker.isVisible() for marker in histogram._markers)
    assert len({band.brush.color().alpha() for band in histogram._ranges}) == 1
    assert readout.isVisible()

    plots = histogram._plots
    viewport = plots.viewport()
    start = plots.mapFromScene(grey.mapToScene(grey.boundingRect().center()))
    end = start + QPoint(40, 0)
    bounds = histogram.bounds()
    qtbot.mouseMove(viewport, pos=start)
    assert viewport.cursor().shape() == Qt.CursorShape.ArrowCursor
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(viewport, pos=end)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
    assert histogram.bounds() == bounds

    qtbot.mouseClick(histogram._channel_buttons.button(0), Qt.MouseButton.LeftButton)
    assert red.movable and histogram._markers[0].isVisible()
    window.cancel_action.trigger()
    QApplication.processEvents()
    assert not readout.isVisible()
    assert window.image.size() == image_size
    assert window.image._view.viewRange() == image_range
    assert histogram._plots.size() == plot_size


def test_histogram_ctrl_arrows_edit_active_or_all_channels(qtbot, window):
    """Resize and move intensity bands by one level and refresh the colour match."""
    rgb = np.array([[[100, 100, 100], [113, 100, 100], [113, 113, 113]]], dtype=np.uint8)
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 0, 0)
    histogram = window.histograms
    original = ((88, 112),) * 3 + ((0, 255),)

    def apply_key(key, expected_bounds, pixels):
        """Verify the keyboard edit and wait for the resulting preview."""
        qtbot.keyClick(window.image, key, Qt.KeyboardModifier.ControlModifier)
        assert histogram.bounds() == expected_bounds
        qtbot.waitUntil(lambda: window.measurement.draft.bounds == expected_bounds)
        assert window.measurement.draft.mask.sum() == pixels

    apply_key(Qt.Key.Key_Up, ((87, 113), *original[1:]), 2)
    assert "R 87–113 (27 levels)" in histogram._range_readout.toPlainText().replace("\u00a0", " ")
    apply_key(Qt.Key.Key_Right, ((88, 114), *original[1:]), 2)
    assert "R 88–114 (27 levels)" in histogram._range_readout.toPlainText().replace("\u00a0", " ")
    apply_key(Qt.Key.Key_Left, ((87, 113), *original[1:]), 2)
    apply_key(Qt.Key.Key_Down, original, 1)

    red_button = histogram._channel_buttons.button(0)
    qtbot.mouseClick(red_button, Qt.MouseButton.LeftButton)
    apply_key(Qt.Key.Key_Up, ((87, 113),) * 3 + ((0, 255),), 3)
    apply_key(Qt.Key.Key_Down, ((88, 112),) * 3 + ((1, 254),), 1)
    assert "K 1–254 (254 levels)" in histogram._range_readout.toPlainText().replace("\u00a0", " ")
    apply_key(Qt.Key.Key_Left, ((87, 111),) * 3 + ((0, 253),), 1)
    apply_key(Qt.Key.Key_Right, ((88, 112),) * 3 + ((1, 254),), 1)

    for band, limits in zip(histogram._ranges, ((0, 1), (254, 255), (0, 255), (100, 100)), strict=True):
        band.setRegion(limits)
    apply_key(Qt.Key.Key_Right, ((1, 2), (254, 255), (0, 255), (101, 101)), 0)
    apply_key(Qt.Key.Key_Down, ((1, 1), (254, 254), (1, 254), (101, 101)), 0)
    assert "G 254–254 (1 level)" in histogram._range_readout.toPlainText().replace("\u00a0", " ")
    apply_key(Qt.Key.Key_Left, ((0, 0), (253, 253), (0, 253), (100, 100)), 0)


def test_paint_erase_and_flood_with_the_selection_toolbar(qtbot, window):
    """Paint a continuous stroke, erase with a larger brush and flood the gap."""
    window._set_still(np.zeros((9, 9, 3), dtype=np.uint8), "Film")
    tools = window.controls.selection_tool
    diameter = window.controls.brush_diameter
    assert diameter.isVisible() and not diameter.isEnabled()
    assert all(diameter.itemText(i) == "" and not diameter.itemIcon(i).isNull() for i in range(diameter.count()))
    brush = tools.findChild(QToolButton, "brush")
    assert brush.iconSize().width() == 28
    assert min(brush.width(), brush.height()) >= 28
    qtbot.mouseClick(brush, Qt.MouseButton.LeftButton)
    assert diameter.isVisible() and diameter.isEnabled()
    diameter.setCurrentIndex(diameter.findData(1))
    assert diameter.toolTip() == "1 px"
    viewport = window.image.viewport()
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=pixel_position(window, 4, 0))
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=pixel_position(window, 4, 8))
    assert window.measurement.draft.mask[:, 4].all()
    assert window.measurement.draft.mask.sum() == 9

    qtbot.mouseClick(tools.findChild(QToolButton, "eraser"), Qt.MouseButton.LeftButton)
    assert diameter.isEnabled()
    diameter.setCurrentIndex(diameter.findData(3))
    click_pixel(qtbot, window, 4, 4)
    assert window.measurement.draft.mask[:, 4].tolist() == [True] * 3 + [False] * 3 + [True] * 3
    qtbot.mouseClick(tools.findChild(QToolButton, "flood"), Qt.MouseButton.LeftButton)
    assert diameter.isVisible() and not diameter.isEnabled()
    click_pixel(qtbot, window, 0, 0)
    assert window.measurement.draft.mask.all()
    qtbot.keyClick(window.image, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    assert window.measurement.regions[1].excluded
    assert window.measurement.pixel_count == 0


def test_brush_outline_tracks_the_pointer_size_and_image_zoom(qtbot, window):
    """Show the real stroke diameter for both tools and hide it outside the view."""
    window._set_still(np.zeros((24, 24, 3), dtype=np.uint8), "Film")
    tools = window.controls.selection_tool
    diameter = window.controls.brush_diameter
    image = window.image
    outline = image._brush_border
    qtbot.mouseClick(tools.findChild(QToolButton, "brush"), Qt.MouseButton.LeftButton)
    diameter.setCurrentIndex(diameter.findData(11))
    qtbot.mouseMove(image.viewport(), pos=pixel_position(window, 12, 12))
    qtbot.waitUntil(outline.isVisible)
    assert outline.pos() == QPointF(12.5, 12.5)
    assert outline.rect().width() == outline.rect().height() == 11

    fitted_width = outline.mapRectToScene(outline.rect()).width()
    image._view.setRange(xRange=(8, 16), yRange=(8, 16), padding=0)
    qtbot.waitUntil(lambda: outline.mapRectToScene(outline.rect()).width() > fitted_width)
    diameter.setCurrentIndex(diameter.findData(3))
    assert outline.rect().width() == 3

    qtbot.mouseClick(tools.findChild(QToolButton, "eraser"), Qt.MouseButton.LeftButton)
    qtbot.mouseMove(image.viewport(), pos=pixel_position(window, 13, 13))
    qtbot.waitUntil(outline.isVisible)
    assert outline.pos() == QPointF(13.5, 13.5)
    assert outline.rect().width() == 3
    QApplication.sendEvent(image, QEvent(QEvent.Type.Leave))
    assert not outline.isVisible()

    window.calibrate_action.trigger()
    assert diameter.isVisible() and not diameter.isEnabled()
    window.cancel_action.trigger()
    assert diameter.isEnabled()


def test_display_adjustments_freeze_and_resume_live_capture(qtbot, window):
    """Preview edits on the latest frame until focus leaves the adjustment controls."""
    first = np.full((12, 12, 3), 30, dtype=np.uint8)
    later = np.full_like(first, 80)
    window.sources.live.click()
    window.camera.frame_ready.emit(first)
    window.activateWindow()
    window.controls.brightness.setFocus()
    qtbot.waitUntil(lambda: not window.camera.running)
    assert "paused" in window.statusBar().currentMessage()

    qtbot.keyClick(window.controls.brightness, Qt.Key.Key_Right)
    still = window.image.displayed_pixels().copy()
    assert not np.array_equal(first, still)
    window.camera.frame_ready.emit(later)
    np.testing.assert_array_equal(window.image.displayed_pixels(), still)
    window.controls.contrast.setFocus()
    assert not window.camera.running

    window.sources.capture.setFocus()
    qtbot.waitUntil(lambda: window.camera.running)
    window.camera.frame_ready.emit(later)
    np.testing.assert_array_equal(window.image.displayed_pixels(), window._adjusted_frame(later))

    tabs = window.controls.display_tabs
    tabs.setCurrentIndex(tabs.count() - 1)
    curve = window.controls.curves
    view = curve._view
    point = curve.mapFromScene(view.mapViewToScene(QPointF(0.5, 0.7)))
    qtbot.mouseClick(curve.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert not window.camera.running
    window.sources.capture.click()
    assert window.measurement is not None
    assert not window.camera.running


@pytest.mark.parametrize("keypad", [False, True])
def test_morphology_shortcuts_close_a_hole_before_accepting(qtbot, window, keypad):
    """Fill a hole with dilation and erosion before committing the trial."""
    rgb = np.full((9, 9, 3), 20, dtype=np.uint8)
    rgb[2:7, 2:7] = 100
    rgb[4, 4] = 20
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 3, 3)
    assert "24 px in preview" in window.controls.preview.text()

    plus_modifier = Qt.KeyboardModifier.KeypadModifier if keypad else Qt.KeyboardModifier.ShiftModifier
    minus_modifier = Qt.KeyboardModifier.KeypadModifier if keypad else Qt.KeyboardModifier.NoModifier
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


def test_copy_with_overlay_and_paste_displayed_pixels(qtbot, window):
    """Copy the adjusted image and use the composited version as a new source."""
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

    window.controls.hue.setValue(30)
    window.controls.yellow_blue.setValue(20)
    qtbot.keyClick(window.image, Qt.Key.Key_Escape)
    qtbot.keyClick(window.image, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert window.source_caption.text().startswith("Clipboard image")
    assert np.array_equal(window.measurement.rgb, overlay)
    assert window.controls.brightness.value() == 0
    assert window.controls.hue.value() == 0
    assert window.controls.yellow_blue.value() == 0
    assert window.measurement.pixel_count == 0
    clipboard.clear()


def test_display_tabs_share_the_adjusted_image_and_reset(qtbot, tmp_path, window, monkeypatch):
    """Share adjusted pixels across the view, histograms and saved PNG."""
    rgb = np.array([[[120, 40, 40], [80, 80, 80]]], dtype=np.uint8)
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 0, 0)
    window.accept_action.trigger()
    selected = window.image._overlay.image.copy()

    controls = window.controls
    tabs = controls.display_tabs
    tab_bar = tabs.tabBar()
    assert controls.brightness.isVisible()
    assert not controls.hue.isVisible()
    controls.brightness.setValue(10)
    qtbot.mouseClick(tab_bar, Qt.MouseButton.LeftButton, pos=tab_bar.tabRect(1).center())
    assert controls.hue.isVisible() and not controls.brightness.isVisible()
    controls.hue.setValue(120)
    controls.saturation.setValue(-50)
    qtbot.mouseClick(tab_bar, Qt.MouseButton.LeftButton, pos=tab_bar.tabRect(2).center())
    assert controls.cyan_red.isVisible() and not controls.hue.isVisible()
    controls.cyan_red.setValue(100)
    controls.magenta_green.setValue(-100)
    controls.yellow_blue.setValue(-100)

    adjusted = [[[145, 75, 55], [185, 65, 65]]]
    assert window.measurement.rgb.tolist() == adjusted
    assert window.image.displayed_pixels().tolist() == adjusted
    assert window.histograms._curves[0].yData[[145, 185]].tolist() == [1, 1]
    assert window.measurement.pixel_count == 1
    np.testing.assert_array_equal(window.image._overlay.image, selected)

    path = tmp_path / "adjusted.png"
    dialog = Mock()
    dialog.exec.return_value = True
    dialog.selectedFiles.return_value = [str(path)]
    monkeypatch.setattr(app, "QFileDialog", Mock(return_value=dialog))
    window.save_action.trigger()
    assert image_to_rgb(QImage(str(path))).tolist() == adjusted

    qtbot.mouseClick(controls.reset_display_button, Qt.MouseButton.LeftButton)
    np.testing.assert_array_equal(window.measurement.rgb, rgb)
    np.testing.assert_array_equal(window.image.displayed_pixels(), rgb)
    assert window.histograms._curves[0].yData[[80, 120]].tolist() == [1, 1]
    assert tabs.currentIndex() == 2
    assert not any(slider.value() for slider in controls._display_sliders)


@pytest.mark.parametrize("live", [False, True])
def test_home_centres_and_fits_the_frame(qtbot, window, live):
    """Fit the entire frame after a pan and zoom on either image source."""
    rgb = np.zeros((48, 64, 3), dtype=np.uint8)
    if live:
        window.sources.live.click()
        window.camera.frame_ready.emit(rgb)
    else:
        window._set_still(rgb, "Film")
    QApplication.processEvents()
    view = window.image._view
    view.setRange(xRange=(10, 20), yRange=(10, 20), padding=0)
    qtbot.keyClick(window.image, Qt.Key.Key_Home)
    (left, right), (top, bottom) = view.viewRange()
    assert (left + right) / 2 == pytest.approx(32)
    assert (top + bottom) / 2 == pytest.approx(24)
    assert right - left >= 64 - 1e-6
    assert bottom - top >= 48 - 1e-6
    assert min((right - left) / 64, (bottom - top) / 48) == pytest.approx(1)


def test_fill_key_updates_the_trial_without_growing_the_outline(qtbot, window):
    """Fill a hole while keeping the outside and the committed total intact."""
    rgb = np.full((7, 7, 3), 10, dtype=np.uint8)
    rgb[1:6, 1:6] = 100
    rgb[2:5, 2:5] = 10
    window._set_still(rgb, "Film")
    click_pixel(qtbot, window, 1, 1)
    qtbot.keyClick(window.image, Qt.Key.Key_F)
    expected = np.zeros((7, 7), dtype=bool)
    expected[1:6, 1:6] = True
    np.testing.assert_array_equal(window.measurement.draft.mask, expected)
    assert window.measurement.pixel_count == 0
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert window.measurement.pixel_count == 25


def test_curves_edit_channels_and_reset(qtbot, window):
    """Edit a channel on the Curves tab and reset it from the Tone tab."""
    rgb = np.full((8, 8, 3), 128, dtype=np.uint8)
    window._set_still(rgb, "Film")
    controls = window.controls
    curve = controls.curves
    tabs = controls.display_tabs
    tab_bar = tabs.tabBar()
    assert not curve.isVisible()
    curves_index = next(index for index in range(tabs.count()) if tabs.tabText(index) == "Curves")
    qtbot.mouseClick(tab_bar, Qt.MouseButton.LeftButton, pos=tab_bar.tabRect(curves_index).center())
    assert curve.isVisible()
    channel = tabs.currentWidget().findChild(QComboBox)
    channel.setCurrentIndex(channel.findText("Red"))
    QApplication.processEvents()
    view = curve._view
    point = curve.mapFromScene(view.mapViewToScene(QPointF(0.5, 0.75)))
    qtbot.mouseClick(curve.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert int(window.measurement.rgb[0, 0, 0]) == pytest.approx(191, abs=3)
    assert window.measurement.rgb[0, 0, 1:].tolist() == [128, 128]

    outside = curve.mapFromScene(view.mapViewToScene(QPointF(0.5, 1.3)))
    qtbot.mousePress(curve.viewport(), Qt.MouseButton.LeftButton, pos=point)
    qtbot.mouseMove(curve.viewport(), pos=outside)
    qtbot.mouseRelease(curve.viewport(), Qt.MouseButton.LeftButton, pos=outside)
    assert window.measurement.rgb[0, 0, 0] >= 253
    assert np.max(curve._curve.yData) == 1
    qtbot.mouseClick(tab_bar, Qt.MouseButton.LeftButton, pos=tab_bar.tabRect(0).center())
    assert controls.brightness.isVisible() and not curve.isVisible()
    assert window.measurement.rgb[0, 0, 0] >= 253
    qtbot.mouseClick(controls.reset_display_button, Qt.MouseButton.LeftButton)
    np.testing.assert_array_equal(window.measurement.rgb, rgb)


def test_curves_plot_grows_with_the_display_pane(qtbot, window):
    """Keep the transfer plot approximately square at different pane widths."""
    controls = window.controls
    tabs = controls.display_tabs
    tabs.setCurrentIndex(tabs.count() - 1)
    splitter = window.findChild(QSplitter)
    splitter.setSizes([240, 660, 380])
    qtbot.waitUntil(lambda: abs(controls.curves.width() - controls.curves.height()) < 25)
    initial_height = controls.curves.height()
    assert initial_height > 240

    splitter.setSizes([240, 500, 540])
    qtbot.waitUntil(lambda: controls.curves.height() > initial_height + 70)
    view = controls.curves._view
    assert view.height() == pytest.approx(view.width(), rel=0.1)


@pytest.mark.parametrize(("unit", "scale", "area"), [("cm", 2, 0.25), ("µm", 0.0002, 25_000_000)])
def test_png_exports_committed_opacity_and_calibration(qtbot, tmp_path, window, monkeypatch, unit, scale, area):
    """Preserve adjusted RGB, all three alpha classes and the calibrated totals."""
    rgb = np.array([[[40, 40, 40], [90, 90, 90], [150, 150, 150]]], dtype=np.uint8)
    window._set_still(rgb, "Film")
    window.controls.scale.setValue(2)
    window.controls.scale.set_unit(LENGTH_UNITS[unit])
    click_pixel(qtbot, window, 0, 0)
    window.accept_action.trigger()
    click_pixel(qtbot, window, 1, 0)
    window.exclude_action.trigger()
    click_pixel(qtbot, window, 2, 0)

    path = tmp_path / "measurement.png"
    dialog = Mock()
    dialog.exec.return_value = True
    dialog.selectedFiles.return_value = [str(path)]
    monkeypatch.setattr(app, "QFileDialog", Mock(return_value=dialog))
    window.save_action.trigger()
    saved = QImage(str(path))
    assert [saved.pixelColor(x, 0).alpha() for x in range(3)] == [255, 26, 64]
    np.testing.assert_array_equal(image_to_rgb(saved), rgb)
    assert saved.text("SelectedPixels") == "1"
    assert saved.text("LengthUnit") == unit
    assert float(saved.text("ScalePxPerUnit")) == pytest.approx(scale)
    assert float(saved.text("SelectedArea")) == pytest.approx(area)
    assert float(saved.text("ScalePxPerCm")) == pytest.approx(2)
    assert float(saved.text("SelectedAreaCm2")) == pytest.approx(0.25)


def test_auto_colour_uses_only_the_trial_pixels_and_corrects_the_whole_image(qtbot, window):
    """Fit the trial colours and apply the correction to unselected pixels too."""
    rgb = np.array(
        [[[100, 120, 80], [104, 124, 84], [240, 240, 240], [102, 121, 83]]],
        dtype=np.uint8,
    )
    button = window.controls.auto_colour_button
    assert not button.isEnabled()
    window._set_still(rgb, "Film")
    assert not button.isEnabled()

    click_pixel(qtbot, window, 2, 0)
    window.accept_action.trigger()
    click_pixel(qtbot, window, 0, 0)
    model = window.measurement
    trial = model.draft.mask.copy()
    overlay = window.image._overlay.image.copy()
    assert trial.tolist() == [[True, True, False, False]]
    assert button.isEnabled()

    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    expected = [[[0, 0, 0], [255, 255, 255], [255, 255, 255], [128, 64, 191]]]
    assert model.rgb.tolist() == expected
    assert window.image.displayed_pixels().tolist() == expected
    assert window.histograms._curves[3].yData[[0, 98, 255]].tolist() == [1, 1, 2]
    assert window.histograms.bounds() == ((0, 255),) * 4
    np.testing.assert_array_equal(model.draft.mask, trial)
    np.testing.assert_array_equal(window.image._overlay.image, overlay)

    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert model.rgb.tolist() == expected
    qtbot.mouseClick(window.controls.reset_display_button, Qt.MouseButton.LeftButton)
    np.testing.assert_array_equal(model.rgb, rgb)
    np.testing.assert_array_equal(model.draft.mask, trial)
    assert window.histograms.bounds()[:3] == ((100, 104), (120, 124), (80, 84))

    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    window._set_still(rgb.copy(), "New image")
    np.testing.assert_array_equal(window.measurement.rgb, rgb)
    assert not button.isEnabled()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
