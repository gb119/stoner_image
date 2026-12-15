"""Main window and microscope image measurement workflow."""

import argparse
import os
import sys
from importlib.metadata import version
from pathlib import Path
from time import monotonic

import numpy as np
from numpy.typing import NDArray
from PyQt6.QtCore import QLibraryInfo, QSettings, Qt, QTimer
from PyQt6.QtGui import QAction, QImageReader, QKeySequence, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .appearance import THEME_MODES, PreferencesDialog, application_palette
from .imaging import CameraFeed, image_to_rgb, rgb_to_image
from .measurement import ROI, Measurement, Polygon, channel_histograms, greyscale
from .panels import ControlsPanel, LinearCalibrationDialog, SourcePanel
from .viewer import ChannelHistograms, ImageView

MICROMETRES_PER_CENTIMETRE = 10_000


class MainWindow(QMainWindow):
    """Coordinate source changes, selection previews, and measurements."""

    def __init__(
        self, camera: CameraFeed | None = None, settings: QSettings | None = None
    ) -> None:
        super().__init__()
        self.setWindowTitle("Stoner Image")
        self.resize(1280, 850)
        self.camera = CameraFeed(self) if camera is None else camera
        self.measurement: Measurement | None = None
        self._frame: NDArray[np.uint8] | None = None
        self._path: Path | None = None
        self._live = False
        self._last_histogram = 0.0
        self._settings = (
            settings if settings is not None else QSettings("gb119", "Stoner Image")
        )
        self._platform_style = QApplication.style().objectName()

        self.sources = SourcePanel()
        self.image = ImageView()
        self.histograms = ChannelHistograms()
        self.controls = ControlsPanel()
        self.source_caption = QLabel("Open an image or start the live feed")
        self.source_caption.setTextFormat(Qt.TextFormat.PlainText)
        self.source_caption.setWordWrap(True)
        self._build_layout()
        self._build_actions()
        appearance = self._settings.value("appearance", "system", type=str)
        if appearance not in THEME_MODES:
            appearance = "system"
        self._apply_appearance(appearance)
        QApplication.styleHints().colorSchemeChanged.connect(self._update_plot_colors)
        self._connect_controls()
        self._update_devices()
        self._refresh_selection()

    def _build_layout(self) -> None:
        center = QWidget()
        layout = QVBoxLayout(center)
        layout.addWidget(self.source_caption)
        layout.addWidget(self.image, stretch=2)
        layout.addWidget(self.histograms, stretch=1)
        self.histograms.setMinimumHeight(200)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.controls)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setMinimumWidth(self.controls.minimumSizeHint().width() + 16)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self.sources)
        splitter.addWidget(center)
        splitter.addWidget(scroll)
        splitter.setSizes([320, 640, 320])
        self.setCentralWidget(splitter)

    def _build_actions(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(
            "&Open image…", QKeySequence.StandardKey.Open, self._open_dialog
        )
        self.save_action = file_menu.addAction(
            "&Save image as PNG…", QKeySequence.StandardKey.Save, self._save_image
        )
        self.save_action.setEnabled(False)
        file_menu.addSeparator()
        file_menu.addAction("&Quit", QKeySequence.StandardKey.Quit, self.close)
        edit = self.menuBar().addMenu("&Edit")
        self.copy_action = edit.addAction(
            "&Copy Image", QKeySequence.StandardKey.Copy, self._copy_image
        )
        self.copy_action.setEnabled(False)
        self.copy_overlay_action = edit.addAction(
            "Copy Image with &Selection",
            QKeySequence("Ctrl+Shift+C"),
            self._copy_with_selection,
        )
        self.paste_action = edit.addAction(
            "&Paste Image", QKeySequence.StandardKey.Paste, self._paste_image
        )
        edit.addSeparator()
        self.preferences_action = edit.addAction(
            "&Preferences…",
            QKeySequence.StandardKey.Preferences,
            self._open_preferences,
        )
        self.preferences_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        view = self.menuBar().addMenu("&View")
        view.addAction("&Fit image", QKeySequence("F"), self.image.fit_image)

        calibrate = self.menuBar().addMenu("&Calibrate")
        self.calibrate_action = calibrate.addAction(
            "From &Linear Feature…", self._begin_calibration
        )
        selection = self.menuBar().addMenu("&Selection")
        self.close_polygon_action = selection.addAction(
            "Close &Polygon", QKeySequence("C"), self.image.close_polygon
        )
        self.dilate_action = selection.addAction(
            "Di&late", QKeySequence("+"), lambda: self._morph_preview(dilate=True)
        )
        self.erode_action = selection.addAction(
            "&Erode", QKeySequence("-"), lambda: self._morph_preview(dilate=False)
        )
        for action, key in (
            (self.dilate_action, Qt.Key.Key_Plus),
            (self.erode_action, Qt.Key.Key_Minus),
        ):
            shortcuts = [
                action.shortcut(),
                QKeySequence(Qt.KeyboardModifier.KeypadModifier | key),
            ]
            if key == Qt.Key.Key_Plus:
                shortcuts.append(QKeySequence(Qt.KeyboardModifier.ShiftModifier | key))
            action.setShortcuts(shortcuts)
        self.dilate_action.setStatusTip("Grow the preview by one pixel.")
        self.erode_action.setStatusTip("Shrink the preview by one pixel.")
        selection.addSeparator()
        self.accept_action = QAction("&Accept", self)
        self.accept_action.setShortcuts([QKeySequence("Return"), QKeySequence("Enter")])
        self.accept_action.triggered.connect(self._accept)
        self.exclude_action = QAction("E&xclude", self)
        self.exclude_action.setShortcuts(
            [QKeySequence("Shift+Return"), QKeySequence("Shift+Enter")]
        )
        self.exclude_action.setStatusTip("Accept the preview as a purple exclusion.")
        self.exclude_action.triggered.connect(lambda: self._accept(excluded=True))
        self.remove_action = selection.addAction(
            "&Delete", QKeySequence("Delete"), self._remove
        )
        self.cancel_action = selection.addAction(
            "&Cancel", QKeySequence("Escape"), self._cancel
        )
        selection.insertAction(self.remove_action, self.accept_action)
        selection.insertAction(self.remove_action, self.exclude_action)
        self.controls.dilate.setDefaultAction(self.dilate_action)
        self.controls.erode.setDefaultAction(self.erode_action)
        self.controls.accept.setDefaultAction(self.accept_action)
        self.controls.exclude.setDefaultAction(self.exclude_action)
        self.controls.remove.setDefaultAction(self.remove_action)
        self.controls.cancel.setDefaultAction(self.cancel_action)

    def _open_preferences(self) -> None:
        dialog = PreferencesDialog(self._appearance, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.accepted.connect(
            lambda: self._choose_appearance(dialog.theme.currentData())
        )
        dialog.open()

    def _choose_appearance(self, mode: str) -> None:
        self._settings.setValue("appearance", mode)
        self._settings.sync()
        self._apply_appearance(mode)

    def _apply_appearance(self, mode: str) -> None:
        self._appearance = mode
        QApplication.styleHints().setColorScheme(THEME_MODES[mode])
        style = self._platform_style if mode == "system" else "fusion"
        if QApplication.style().objectName() != style:
            QApplication.setStyle(style)
        palette = (
            QPalette() if mode == "system" else application_palette(mode == "dark")
        )
        QApplication.setPalette(palette)
        QApplication.setAttribute(
            Qt.ApplicationAttribute.AA_DontUseNativeDialogs, mode != "system"
        )
        self._update_plot_colors()

    def _update_plot_colors(self) -> None:
        dark = self._appearance == "dark" or (
            self._appearance == "system"
            and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )
        self.image.set_dark_mode(dark)
        self.histograms.set_dark_mode(dark)

    def _connect_controls(self) -> None:
        QApplication.clipboard().dataChanged.connect(self._update_paste_action)
        self._update_paste_action()
        self.sources.image_chosen.connect(self.open_image)
        self.sources.live_requested.connect(self._start_live)
        self.sources.capture_requested.connect(self._capture)
        self.camera.devices_changed.connect(self._update_devices)
        self.camera.frame_ready.connect(self._show_live_frame)
        self.camera.failed.connect(self._camera_failed)
        self.image.pixel_clicked.connect(self._select_pixel)
        self.image.roi_selected.connect(self._select_roi)
        self.image.polygon_selected.connect(self._select_polygon)
        self.image.polygon_drawing_changed.connect(self._sync_preview)
        self.image.calibration_anchor_set.connect(self._prompt_calibration_endpoint)
        self.image.calibration_line_measured.connect(self._enter_calibration_length)
        self.controls.selection_tool.currentIndexChanged.connect(
            self._update_selection_tool
        )
        self.controls.brightness.valueChanged.connect(self._render_image)
        self.controls.contrast.valueChanged.connect(self._render_image)
        self.controls.scale.valueChanged.connect(self._update_totals)
        self._preview_timer = QTimer(self, singleShot=True, interval=16)
        self._preview_timer.timeout.connect(self._update_preview)
        self.histograms.ranges_changed.connect(self._queue_preview)

    def _update_devices(self) -> None:
        self.sources.update_cameras(self.camera.devices())

    def _open_dialog(self) -> None:
        if path := self.sources.open_dialog():
            self.open_image(path)

    def _update_paste_action(self) -> None:
        data = QApplication.clipboard().mimeData()
        self.paste_action.setEnabled(data is not None and data.hasImage())

    def _copy_image(self, *, with_selection: bool = False) -> None:
        rgb = self.image.displayed_pixels(with_selection=with_selection)
        if rgb is not None:
            QApplication.clipboard().setImage(rgb_to_image(rgb))
            message = (
                "Copied image with selection." if with_selection else "Copied image."
            )
            self.statusBar().showMessage(message, 4000)

    def _copy_with_selection(self) -> None:
        self._copy_image(with_selection=True)

    def _paste_image(self) -> None:
        image = QApplication.clipboard().image()
        if not image.isNull() and self._can_change_source():
            self._path = None
            self.controls.reset_display()
            self._set_still(image_to_rgb(image), "Clipboard image")

    def open_image(self, filename: str) -> None:
        """Open a saved image and apply its metadata orientation before measuring."""
        path = Path(filename).resolve()
        if path == self._path:
            return
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self.statusBar().showMessage(
                f"Could not open {path.name}. {reader.errorString()}", 8000
            )
        elif self._can_change_source():
            self._set_still(image_to_rgb(image), path.name)
            self._path = path

    def _can_change_source(self) -> bool:
        model = self.measurement
        if model is None or not (model.regions or model.draft):
            return True
        choice = QMessageBox.question(
            self,
            "Change image",
            "Open the new source and discard the selections on this image?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return choice == QMessageBox.StandardButton.Yes

    def _start_live(self) -> None:
        device = self.sources.camera.currentData()
        if device is None or not self._can_change_source():
            return
        self._preview_timer.stop()
        self._path = None
        self.measurement = None
        self._frame = None
        self._last_histogram = 0.0
        self._live = True
        self.save_action.setEnabled(False)
        self.copy_action.setEnabled(False)
        self.sources.capture.setEnabled(False)
        self.source_caption.setText(f"Live • {device.description()}")
        self.image.clear_image()
        self.histograms.clear_counts()
        self._refresh_selection()
        self.statusBar().showMessage("Waiting for a camera frame…")
        self.camera.start(device)

    def _show_live_frame(self, rgb: NDArray[np.uint8]) -> None:
        if not self._live:
            return
        fit = self._frame is None or rgb.shape != self._frame.shape
        self._frame = rgb
        self._render_image(fit=fit)
        if fit:
            self.sources.capture.setEnabled(True)
            self.copy_action.setEnabled(True)
            self.statusBar().showMessage("Capture a frame to begin measuring.")
        now = monotonic()
        if now - self._last_histogram >= 0.3:
            self._last_histogram = now
            self.histograms.set_counts(channel_histograms(rgb, greyscale(rgb)))

    def _capture(self) -> None:
        if self._live and self._frame is not None:
            self._set_still(self._frame, "Captured frame")

    def _camera_failed(self, description: str) -> None:
        if not self._live:
            return
        if self._frame is not None:
            self._capture()
        else:
            self._stop_live()
            self.source_caption.setText("Camera unavailable")
        self.statusBar().showMessage(f"Camera error. {description}", 8000)

    def _stop_live(self) -> None:
        self._live = False
        self.camera.stop()
        self.sources.capture.setEnabled(False)

    def _set_still(self, rgb: NDArray[np.uint8], name: str) -> None:
        self._preview_timer.stop()
        self._stop_live()
        self.image.clear_image()
        self._frame = rgb
        self.measurement = Measurement(rgb)
        self.histograms.set_counts(channel_histograms(rgb, self.measurement.grey))
        height, width = rgb.shape[:2]
        self.source_caption.setText(f"{name}  ·  {width:,} × {height:,} px")
        self._render_image(fit=True)
        self._refresh_selection()
        self.save_action.setEnabled(True)
        self.copy_action.setEnabled(True)
        self.statusBar().showMessage(
            "Choose a point or draw an ROI to start a selection.", 5000
        )

    def _save_image(self) -> None:
        if self.measurement is None:
            return
        dialog = QFileDialog(
            self, "Save image", str(self.sources.root_path), "PNG image (*.png)"
        )
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("png")
        dialog.selectFile("microscope.png")
        if not dialog.exec():
            return
        (path,) = dialog.selectedFiles()
        if rgb_to_image(self.measurement.rgb).save(path, "PNG"):
            self.statusBar().showMessage(f"Saved {path}", 5000)
        else:
            self.statusBar().showMessage(f"Could not save {path}", 8000)

    def _render_image(self, _value: int = 0, *, fit: bool = False) -> None:
        if self._frame is None:
            return
        brightness = self.controls.brightness.value()
        contrast = self.controls.contrast.value()
        rgb = self._frame
        if brightness or contrast:
            values = (np.arange(256) - 127.5) * (2 ** (contrast / 50)) + 127.5
            table = np.clip(values + brightness * 2.55, 0, 255).astype(np.uint8)
            rgb = table[rgb]
        self.image.show_rgb(rgb, fit=fit)

    def _begin_calibration(self) -> None:
        self.image.begin_calibration()
        self.image.setFocus(Qt.FocusReason.OtherFocusReason)
        self.statusBar().showMessage("Click the start of the feature. Esc cancels.")
        self._sync_preview()

    def _prompt_calibration_endpoint(self) -> None:
        self.statusBar().showMessage("Click the other end of the feature. Esc cancels.")

    def _enter_calibration_length(self, pixel_length: float) -> None:
        model = self.measurement
        scale = self.controls.scale
        limits = (10 ** -scale.decimals(), scale.maximum())
        dialog = LinearCalibrationDialog(pixel_length, limits, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        def finish(result: int) -> None:
            if self.measurement is not model:
                return
            self._end_calibration()
            if result == QDialog.DialogCode.Accepted:
                scale.setValue(dialog.pixels_per_centimetre)
                self.statusBar().showMessage(
                    f"Scale set to {scale.value():,.6g} px/cm.", 5000
                )

        dialog.finished.connect(finish)
        dialog.open()

    def _end_calibration(self) -> None:
        self.image.end_calibration()
        self.statusBar().clearMessage()
        self._sync_preview()

    def _select_pixel(self, x: int, y: int) -> None:
        if model := self.measurement:
            self._preview_timer.stop()
            model.select((x, y))
            self._refresh_selection()

    def _select_roi(self, roi: ROI) -> None:
        if model := self.measurement:
            if model.select_roi(roi) is None:
                self.statusBar().showMessage(
                    "The ROI contains no unselected pixels.", 5000
                )
                return
            self._preview_timer.stop()
            self._refresh_selection()

    def _select_polygon(self, polygon: Polygon) -> None:
        if model := self.measurement:
            if model.select_polygon(polygon) is None:
                self.statusBar().showMessage(
                    "The polygon encloses no available pixels.", 5000
                )
                return
            self._preview_timer.stop()
            self._refresh_selection()

    def _queue_preview(self) -> None:
        if not self._preview_timer.isActive():
            self._preview_timer.start()

    def _update_preview(self) -> None:
        if model := self.measurement:
            model.update_bounds(self.histograms.bounds())
            self._sync_preview()

    def _refresh_selection(self) -> None:
        model = self.measurement
        draft = model.draft if model is not None else None
        self.histograms.show_sample(draft.sample_counts if draft is not None else None)
        if draft is not None and draft.seed is not None and draft.bounds is not None:
            self.histograms.show_selection(draft.bounds, model.values_at(draft.seed))
        else:
            self.histograms.clear_selection()
        self._update_selection_tool()
        self._update_totals()

    def _update_selection_tool(self) -> None:
        enabled = self.measurement is not None
        self.image.set_selection_tool(
            self.controls.selection_tool.currentData() if enabled else None
        )
        self._sync_preview()

    def _sync_preview(self) -> None:
        model = self.measurement
        draft = model.draft if model is not None else None
        count = int(np.count_nonzero(draft.mask)) if draft is not None else 0
        drawing_line = self.image.calibrating
        drawing_polygon = self.image.drawing_polygon
        idle = not (drawing_line or drawing_polygon)
        can_modify_preview = bool(count) and idle
        can_morph = can_modify_preview and draft is not None and draft.seed is not None
        self.close_polygon_action.setEnabled(self.image.can_close_polygon)
        self.calibrate_action.setEnabled(model is not None and not drawing_line)
        self.controls.selection_tool.setEnabled(model is not None and not drawing_line)
        self.accept_action.setEnabled(can_modify_preview)
        self.exclude_action.setEnabled(can_modify_preview)
        self.dilate_action.setEnabled(can_morph)
        self.erode_action.setEnabled(can_morph)
        self.remove_action.setEnabled(draft is not None and idle)
        self.cancel_action.setEnabled(draft is not None or not idle)
        self.copy_overlay_action.setEnabled(
            model is not None and bool(count or model.regions)
        )
        if drawing_polygon:
            self.controls.preview.setText(
                "Click vertices. Close with C or click the first vertex."
            )
        elif draft is not None:
            hint = "Drag the histogram edges to adjust the match."
            if draft.polygon is not None:
                hint = "Press Enter to include or Shift+Enter to exclude."
            elif not count:
                hint = "Adjust the histogram ranges or choose a new seed."
            self.controls.preview.setText(f"{count:,} px in preview\n{hint}")
        elif self._live:
            self.controls.preview.setText("Capture a frame to measure.")
        elif (
            model is not None
            and self.controls.selection_tool.currentData() == "polygon"
        ):
            self.controls.preview.setText("Click along the outline to draw a polygon.")
        elif (
            model is not None and self.controls.selection_tool.currentData() is not None
        ):
            self.controls.preview.setText("Drag over a representative patch of film.")
        else:
            self.controls.preview.setText("Select a film pixel to begin.")
        self.image.show_regions(model)

    def _morph_preview(self, *, dilate: bool) -> None:
        if model := self.measurement:
            self._preview_timer.stop()
            model.update_bounds(self.histograms.bounds())
            model.morph_preview(dilate=dilate)
            self._sync_preview()

    def _accept(self, *, excluded: bool = False) -> None:
        if model := self.measurement:
            self._preview_timer.stop()
            model.update_bounds(self.histograms.bounds())
            if model.accept(excluded=excluded):
                self._refresh_selection()
                if excluded:
                    self.statusBar().showMessage(
                        "Region excluded from the area total.", 5000
                    )
                else:
                    self.statusBar().clearMessage()
            else:
                self._sync_preview()

    def _remove(self) -> None:
        if model := self.measurement:
            self._preview_timer.stop()
            model.remove()
            self._refresh_selection()

    def _cancel(self) -> None:
        if self.image.calibrating:
            self._end_calibration()
            return
        if self.image.drawing_polygon:
            self.image.cancel_polygon()
            return
        if model := self.measurement:
            self._preview_timer.stop()
            model.draft = None
            self._refresh_selection()

    def _update_totals(self) -> None:
        model = self.measurement
        pixels = model.pixel_count if model is not None else 0
        scale = self.controls.scale.value()
        area_um2 = (
            model.area(scale / MICROMETRES_PER_CENTIMETRE)
            if model is not None
            else None
        )
        self.controls.pixels.setText(f"{pixels:,} px")
        if scale > 0:
            area_cm2 = (area_um2 or 0) / MICROMETRES_PER_CENTIMETRE**2
            self.controls.area.setText(f"{area_cm2:,.6g} cm²")
        else:
            self.controls.area.setText("Set a scale to calculate area")

    def closeEvent(self, event) -> None:
        self._stop_live()
        self._preview_timer.stop()
        self.image.close()
        self.histograms.close()
        super().closeEvent(event)


def main(argv: list[str] | None = None) -> int:
    """Run the application or open a microscope image from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="path to a saved microscope image")
    parser.add_argument("--version", action="version", version=version("stoner-image"))
    args = parser.parse_args(argv)
    if sys.platform == "win32":
        plugins = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))
        if (plugins / "multimedia" / "windowsmediaplugin.dll").is_file():
            os.environ.setdefault("QT_MEDIA_BACKEND", "windows")
    application = QApplication([parser.prog])
    window = MainWindow()
    if args.image:
        window.open_image(args.image)
    window.show()
    return application.exec()
