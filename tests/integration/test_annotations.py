"""Exercise annotation placement, export and preferences through the app."""

from unittest.mock import Mock

import numpy as np

import pytest
from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QColor, QImage, QMouseEvent
from PyQt6.QtWidgets import QApplication, QColorDialog, QDialogButtonBox, QPushButton, QTabWidget

from stoner_image import app
from stoner_image.appearance import PreferencesDialog
from stoner_image.imaging import rgb_to_image
from stoner_image.panels import LinearCalibrationDialog, ScaleBarDialog


def _image_position(window, x, y):
    """Map an image coordinate to a viewport position."""
    QApplication.processEvents()
    scene = window.image._image.mapToScene(QPointF(x, y))
    return window.image.mapFromScene(scene)


def _click_image(qtbot, window, x, y):
    """Send a left click to a point expressed in image coordinates."""
    qtbot.mouseClick(window.image.viewport(), Qt.MouseButton.LeftButton, pos=_image_position(window, x, y))


def _move_image(window, x, y):
    """Send a pointer movement to a point expressed in image coordinates."""
    viewport = window.image.viewport()
    position = _image_position(window, x, y)
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(position),
        QPointF(viewport.mapToGlobal(position)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(viewport, move)


def _rgba(image):
    """Read a Qt image as straight RGBA, including pixels with low opacity."""
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(rgba.constBits().asstring(rgba.sizeInBytes()), dtype=np.uint8).reshape(
        rgba.height(), rgba.width(), 4
    )


def test_full_width_calibration_and_dimension_png(qtbot, window, tmp_path, monkeypatch):
    """Measure against the full source width and export opaque annotation pixels."""
    rgb = np.empty((80, 120, 3), dtype=np.uint8)
    rgb[:, :40] = 40
    rgb[:, 40:80] = 90
    rgb[:, 80:] = 150
    window._set_still(rgb, "Film")
    assert not window.dimension_action.isEnabled()
    assert not window.scale_bar_action.isEnabled()
    calibrate = next(action.menu() for action in window.menuBar().actions() if action.text() == "&Calibrate")
    assert window.image_width_action in calibrate.actions()
    window.image_width_action.trigger()
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), LinearCalibrationDialog))
    dialog = QApplication.activeModalWidget()
    dialog.length.setValue(3)
    qtbot.mouseClick(dialog.buttons.button(QDialogButtonBox.StandardButton.Ok), Qt.MouseButton.LeftButton)
    assert window.controls.scale.value() == 40

    _click_image(qtbot, window, 10, 70)
    window.accept_action.trigger()
    _click_image(qtbot, window, 60, 70)
    window.exclude_action.trigger()
    alpha = window.measurement.selection_alpha()
    assert alpha[0, [0, 40, 80]].tolist() == [255, 26, 64]

    qtbot.mouseClick(window.controls.add_dimension, Qt.MouseButton.LeftButton)
    _click_image(qtbot, window, 100, 40)
    _click_image(qtbot, window, 20, 40)
    layer = window.image.annotation_layer
    assert window.image.annotation_active and not layer.annotations
    _move_image(window, 60, 58)
    assert abs(layer._preview.offset) > 10
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    assert not window.image.annotation_active
    [dimension] = layer.annotations
    assert dimension.offset == 0
    labels = Mock(wraps=layer._label_path)
    monkeypatch.setattr(layer, "_label_path", labels)

    path = tmp_path / "annotated.png"
    save_dialog = Mock()
    save_dialog.exec.return_value = True
    save_dialog.selectedFiles.return_value = [str(path)]
    monkeypatch.setattr(app, "QFileDialog", Mock(return_value=save_dialog))
    window.save_action.trigger()
    saved = QImage(str(path))
    pixels = _rgba(saved)
    marks = np.any(pixels[..., :3] != rgb, axis=2)
    assert all(marks[:, columns].any() for columns in (slice(0, 40), slice(40, 80), slice(80, 120)))
    assert np.all(pixels[..., 3][marks] == 255)
    np.testing.assert_array_equal(pixels[..., 3][~marks], alpha[~marks])
    np.testing.assert_array_equal(window.measurement.rgb, rgb)
    assert saved.text("SelectedPixels") == str(80 * 40)
    length, unit = labels.call_args.args[2].split()
    assert float(length) == pytest.approx(2, rel=0.01)
    assert unit == "cm"


def test_dimension_third_click_places_parallel_line_with_extensions(qtbot, window):
    """Preview a perpendicular offset and export both extension lines after placement."""
    rgb = np.full((130, 170, 3), 80, dtype=np.uint8)
    window._set_still(rgb, "Film")
    window.controls.scale.setValue(25)
    qtbot.mouseClick(window.controls.add_dimension, Qt.MouseButton.LeftButton)
    _click_image(qtbot, window, 40, 50)
    _click_image(qtbot, window, 100, 95)

    layer = window.image.annotation_layer
    _move_image(window, 93, 57)
    preview = layer._preview
    assert preview.offset == pytest.approx(26.2, abs=0.5)
    assert window.image.annotation_active and not layer.annotations
    export = rgb_to_image(rgb, alpha=np.full(rgb.shape[:2], 64, dtype=np.uint8))
    layer.composite(export)
    assert np.all(_rgba(export)[..., 3] == 64)

    _click_image(qtbot, window, 93, 57)
    assert not window.image.annotation_active and layer._preview is None
    [placed] = layer.annotations
    assert placed == preview
    measured, line = placed.measured, placed.dimension_line
    assert measured.length() == pytest.approx(75, abs=0.5)
    assert (line.dx(), line.dy()) == pytest.approx((measured.dx(), measured.dy()))
    displacement = line.p1() - measured.p1()
    assert QPointF.dotProduct(displacement, measured.p2() - measured.p1()) == pytest.approx(0, abs=1e-9)

    layer.composite(export)
    alpha = _rgba(export)[..., 3]
    for point in ((measured.p1() + line.p1()) / 2, (measured.p2() + line.p2()) / 2, line.center()):
        x, y = int(point.x()), int(point.y())
        assert np.any(alpha[y - 1 : y + 2, x - 1 : x + 2] == 255)
    middle = measured.center()
    assert alpha[int(middle.y()), int(middle.x())] == 64


@pytest.mark.parametrize("labelled", [False, True])
def test_scale_bar_length_thickness_and_optional_label(qtbot, window, labelled):
    """Place a scale bar at the image edge and export only committed markings."""
    rgb = np.full((80, 120, 3), 80, dtype=np.uint8)
    window._set_still(rgb, "Film")
    window.controls.scale.setValue(20)
    qtbot.mouseClick(window.controls.add_scale_bar, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), ScaleBarDialog))
    dialog = QApplication.activeModalWidget()
    dialog.length.setValue(1.5)
    dialog.thickness.setValue(5)
    dialog.show_length.setChecked(labelled)
    qtbot.mouseClick(
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok), Qt.MouseButton.LeftButton
    )
    assert window.image.annotation_active

    layer = window.image.annotation_layer
    _move_image(window, 2, 45)
    assert layer._preview is not None
    export = rgb_to_image(rgb)
    layer.composite(export)
    np.testing.assert_array_equal(_rgba(export)[..., :3], rgb)

    _click_image(qtbot, window, 2, 45)
    [(rect, show_length)] = layer.annotations
    assert (rect.left(), rect.width(), rect.height(), show_length) == (0, 30, 5, labelled)
    layer.composite(export)
    exported_rgb = _rgba(export)[..., :3]
    white = np.all(exported_rgb == 255, axis=2)
    bar_row = int(rect.center().y())
    assert white[bar_row, :30].all()
    assert not white[bar_row, 30:].any()
    bar_top = int(rect.top())
    np.testing.assert_array_equal(exported_rgb[bar_top - 4 : bar_top - 1], rgb[bar_top - 4 : bar_top - 1])
    assert bool(white[: bar_top - 4].any()) == labelled

    window.dimension_action.trigger()
    _click_image(qtbot, window, 30, 50)
    _click_image(qtbot, window, 70, 60)
    window.cancel_action.trigger()
    assert not window.image.annotation_active and layer._preview is None
    assert len(layer.annotations) == 1
    window.undo_annotation_action.trigger()
    assert not layer.annotations


def test_sidebar_layout_and_remove_nearest_annotation(qtbot, window):
    """Show the summary on the left and remove the nearest mark from the right toolbar."""
    controls = window.controls
    source_layout = window.sources.layout()
    assert [source_layout.itemAt(i).widget().title() for i in range(source_layout.count())] == [
        "Live camera",
        "Accepted area",
        "Saved images",
    ]
    assert source_layout.itemAt(1).widget() is controls.accepted_area
    annotation_group = controls.remove_annotation.parentWidget()
    annotation_index = controls.layout().indexOf(annotation_group)
    assert controls.layout().itemAt(annotation_index - 1).widget().title() == "Selection"
    assert controls.add_dimension.parentWidget() is annotation_group
    assert controls.add_scale_bar.parentWidget() is annotation_group
    for button, name in (
        (controls.add_dimension, "Add Dimension"),
        (controls.add_scale_bar, "Add Scale Bar"),
        (controls.remove_annotation, "Remove Annotation"),
    ):
        assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
        assert not button.icon().isNull()
        assert button.accessibleName() == button.toolTip() == name

    window._set_still(np.full((90, 150, 3), 80, dtype=np.uint8), "Film")
    window.controls.scale.setValue(20)
    assert not controls.remove_annotation.isEnabled()
    qtbot.mouseClick(controls.add_dimension, Qt.MouseButton.LeftButton)
    _click_image(qtbot, window, 10, 35)
    _click_image(qtbot, window, 140, 35)
    qtbot.keyClick(window.image, Qt.Key.Key_Return)
    qtbot.mouseClick(controls.add_scale_bar, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), ScaleBarDialog))
    dialog = QApplication.activeModalWidget()
    dialog.length.setValue(1.5)
    qtbot.mouseClick(
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok), Qt.MouseButton.LeftButton
    )
    _click_image(qtbot, window, 25, 65)
    _click_image(qtbot, window, 145, 80)
    draft = window.measurement.draft
    assert draft is not None
    layer = window.image.annotation_layer
    _, scale_bar = layer.annotations

    window.controls.scale.setValue(0)
    qtbot.mouseClick(controls.remove_annotation, Qt.MouseButton.LeftButton)
    assert controls.remove_annotation.isChecked()
    assert window.image.removing_annotation and window.cancel_action.isEnabled()
    window.activateWindow()
    qtbot.waitUntil(window.isActiveWindow)
    qtbot.keyClick(window.image, Qt.Key.Key_Escape)
    assert not controls.remove_annotation.isChecked()
    assert len(layer.annotations) == 2

    qtbot.mouseClick(controls.remove_annotation, Qt.MouseButton.LeftButton)
    window.image._view.setRange(xRange=(5, 110), yRange=(25, 82), padding=0)
    # The click is closer to the line's endpoint than to the scale bar, even
    # though the scale bar centre is much closer than the long line's centre.
    _click_image(qtbot, window, 15, 37)
    assert layer.annotations == [scale_bar]
    assert not controls.remove_annotation.isChecked()
    assert window.measurement.draft is draft

    qtbot.mouseClick(controls.remove_annotation, Qt.MouseButton.LeftButton)
    _click_image(qtbot, window, 25, 65)
    assert not layer.annotations
    assert not controls.remove_annotation.isEnabled()


def test_overlay_colours_and_annotation_font_are_applied_and_saved(qtbot, window, monkeypatch):
    """Save all swatches and the label typeface and apply them to an existing image."""
    rgb = np.empty((80, 120, 3), dtype=np.uint8)
    rgb[:, :40] = 40
    rgb[:, 40:80] = 90
    rgb[:, 80:] = 150
    window._set_still(rgb, "Film")
    for x, action in ((20, window.accept_action), (60, window.exclude_action)):
        _click_image(qtbot, window, x, 70)
        action.trigger()
    _click_image(qtbot, window, 100, 70)
    window.controls.scale.setValue(30)
    window.dimension_action.trigger()
    _click_image(qtbot, window, 25, 35)
    _click_image(qtbot, window, 90, 35)
    qtbot.keyClick(window.image, Qt.Key.Key_Enter)

    chosen = {
        "Trial selection": QColor("#ff0000"),
        "Accepted selection": QColor("#00ff00"),
        "Excluded selection": QColor("#0000ff"),
        "Annotations": QColor("#bb00bb"),
    }
    monkeypatch.setattr(QColorDialog, "getColor", lambda _initial, _parent, title: chosen[title])
    window.preferences_action.trigger()
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), PreferencesDialog))
    dialog = QApplication.activeModalWidget()
    tabs = dialog.findChild(QTabWidget)
    tabs.setCurrentIndex(1)
    for button in tabs.currentWidget().findChildren(QPushButton):
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    tabs.setCurrentIndex(2)
    dialog.annotation_font_family.setCurrentIndex(1)
    family = dialog.annotation_font_family.currentData()
    dialog.annotation_font_size.setValue(17)
    dialog.accept()

    mask = window.image._overlay.image
    assert mask[0, [20, 60, 100]].tolist() == [[0, 255, 0, 115], [0, 0, 255, 145], [255, 0, 0, 155]]
    layer = window.image.annotation_layer
    labels = Mock(wraps=layer._label_path)
    monkeypatch.setattr(layer, "_label_path", labels)
    export = rgb_to_image(rgb)
    layer.composite(export)
    assert np.any(np.all(_rgba(export)[..., :3] == [187, 0, 187], axis=2))
    font = labels.call_args.args[3]
    assert (font.family(), font.pixelSize()) == (family, 17)

    window.preferences_action.trigger()
    qtbot.waitUntil(lambda: isinstance(QApplication.activeModalWidget(), PreferencesDialog))
    dialog = QApplication.activeModalWidget()
    assert set(dialog.colours.values()) == {colour.name() for colour in chosen.values()}
    assert dialog.annotation_font_family.currentData() == family
    assert dialog.annotation_font_size.value() == 17
    dialog.reject()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
