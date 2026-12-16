"""Main window and microscope image measurement workflow."""

import argparse
import os
import sys
from functools import partial
from html import escape
from importlib.metadata import distribution, version
from pathlib import Path
from time import monotonic

import numpy as np
from numpy.typing import NDArray

from PyQt6.QtCore import QLibraryInfo, QSettings, QSize, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QIcon, QImageReader, QKeySequence, QPalette
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from . import APP_ICON, APP_USER_MODEL_ID
from .adjustments import ColourCorrection, adjust_display
from .appearance import (
    THEME_MODES,
    PreferencesDialog,
    annotation_font_preferences,
    application_palette,
    font_size_preference,
    image_colour_preferences,
    length_unit_preference,
)
from .imaging import CameraFeed, image_to_rgb, rgb_to_image
from .measurement import ROI, Draft, Measurement, Pixel, Polygon, channel_histograms, greyscale
from .panels import ControlsPanel, LinearCalibrationDialog, ScaleBarDialog, SourcePanel
from .units import LENGTH_UNITS
from .viewer import ChannelHistograms, ImageView

SETTINGS_ID = ("gb119", "Stoner Image")
USER_GUIDE_FILE = Path(__file__).with_name("help") / "stoner_image.chm"
USER_GUIDE_URL = "https://gb119.github.io/stoner_image/index.html"


class MainWindow(QMainWindow):
    """Coordinate image acquisition, selection previews and measurements.

    Args:
        camera (CameraFeed | None):
            Camera interface to use. Create a Qt camera feed when omitted.
        settings (QSettings | None):
            Settings store to use. Open the application's normal store when omitted.

    Attributes:
        camera (CameraFeed):
            Interface for monitoring and capturing microscope images.
        measurement (Measurement | None):
            Measurement model for the current still image, if available.
        sources (SourcePanel):
            Camera selector and saved-image browser.
        image (ImageView):
            Current frame and interactive selection overlays.
        histograms (ChannelHistograms):
            Channel plots and selection range controls.
        controls (ControlsPanel):
            Display, calibration and selection controls.
        source_caption (QLabel):
            Current source description.
        save_action (QAction):
            Save the current adjusted still image as a PNG.
        copy_action (QAction):
            Copy the displayed pixels to the clipboard.
        copy_overlay_action (QAction):
            Copy the displayed pixels with the selection overlays.
        paste_action (QAction):
            Open a clipboard image as a new source.
        preferences_action (QAction):
            Open the application preferences dialog.
        calibrate_action (QAction):
            Start calibration from a known linear feature.
        image_width_action (QAction):
            Set the image calibration from its full physical width.
        dimension_action (QAction):
            Place a dimension with two measured endpoints.
        scale_bar_action (QAction):
            Configure and place a scale bar.
        remove_annotation_action (QAction):
            Arm the tool that removes the annotation nearest an image click.
        undo_annotation_action (QAction):
            Remove the most recently placed annotation.
        close_polygon_action (QAction):
            Close the active polygon outline.
        dilate_action (QAction):
            Grow the current colour-matching preview by one pixel.
        erode_action (QAction):
            Shrink the current colour-matching preview by one pixel.
        fill_action (QAction):
            Fill the holes enclosed by the trial selection.
        accept_action (QAction):
            Commit the preview as an included region.
        exclude_action (QAction):
            Commit the preview as an excluded region.
        remove_action (QAction):
            Delete the region being edited or discard a new preview.
        cancel_action (QAction):
            Cancel the current calibration, annotation placement, outline or preview.
    """

    def __init__(self, camera: CameraFeed | None = None, settings: QSettings | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Stoner Image")
        self.resize(1280, 850)
        self.camera = CameraFeed(self) if camera is None else camera
        self.measurement: Measurement | None = None
        self._frame: NDArray[np.uint8] | None = None
        self._colour_correction: ColourCorrection | None = None
        self._path: Path | None = None
        self._live = False
        self._live_paused = False
        self._last_histogram = 0.0
        self._settings = settings if settings is not None else QSettings(*SETTINGS_ID)
        self._menu_font_size = font_size_preference(self._settings)
        self._platform_style = QApplication.style().objectName()

        self.controls = ControlsPanel(length_unit=length_unit_preference(self._settings))
        self.sources = SourcePanel(accepted_area=self.controls.accepted_area)
        self.image = ImageView()
        self.image.set_image_colours(image_colour_preferences(self._settings))
        self.image.annotation_layer.set_label_font(*annotation_font_preferences(self._settings))
        self.histograms = ChannelHistograms()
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
        """Arrange the source browser, image, histograms and controls."""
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
        """Create the menus, shortcuts and shared control actions."""
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("&File")
        file_menu.addAction("&Open image…", QKeySequence.StandardKey.Open, self._open_dialog)
        self.save_action = file_menu.addAction("&Save image as PNG…", QKeySequence.StandardKey.Save, self._save_image)
        self.save_action.setEnabled(False)
        file_menu.addSeparator()
        file_menu.addAction("&Quit", QKeySequence.StandardKey.Quit, self.close)
        edit = menu_bar.addMenu("&Edit")
        self.copy_action = edit.addAction("&Copy Image", QKeySequence.StandardKey.Copy, self._copy_image)
        self.copy_action.setEnabled(False)
        self.copy_overlay_action = edit.addAction(
            "Copy Image with &Selection",
            QKeySequence("Ctrl+Shift+C"),
            self._copy_with_selection,
        )
        self.paste_action = edit.addAction("&Paste Image", QKeySequence.StandardKey.Paste, self._paste_image)
        edit.addSeparator()
        self.preferences_action = edit.addAction(
            "&Preferences…",
            QKeySequence.StandardKey.Preferences,
            self._open_preferences,
        )
        self.preferences_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        view = menu_bar.addMenu("&View")
        view.addAction("&Fit image", QKeySequence("Home"), self.image.fit_image)

        calibrate = menu_bar.addMenu("&Calibrate")
        self.calibrate_action = calibrate.addAction("From &Linear Feature…", self._begin_calibration)
        self.image_width_action = calibrate.addAction("Set &Image Width…", self._calibrate_image_width)
        annotate = menu_bar.addMenu("A&nnotate")
        self.dimension_action = annotate.addAction("Add &Dimension", self._begin_dimension)
        self.scale_bar_action = annotate.addAction("Add &Scale Bar…", self._configure_scale_bar)
        self.remove_annotation_action = annotate.addAction("&Remove Annotation")
        self.remove_annotation_action.setCheckable(True)
        self.remove_annotation_action.triggered.connect(self._toggle_remove_annotation)
        self.undo_annotation_action = annotate.addAction("Remove &Last Annotation", self._undo_annotation)
        selection = menu_bar.addMenu("&Selection")
        self.close_polygon_action = selection.addAction("Close &Polygon", QKeySequence("C"), self.image.close_polygon)
        self.fill_action = selection.addAction("&Fill holes", QKeySequence("F"), self._fill_preview)
        self.dilate_action = selection.addAction(
            "Di&late", QKeySequence("+"), lambda: self._morph_preview(dilate=True)
        )
        self.erode_action = selection.addAction("&Erode", QKeySequence("-"), lambda: self._morph_preview(dilate=False))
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
        self._colour_range_actions = (
            selection.addAction(
                "Expand colour range", QKeySequence("Ctrl+Up"), partial(self.histograms.adjust_ranges, expand=1)
            ),
            selection.addAction(
                "Reduce colour range", QKeySequence("Ctrl+Down"), partial(self.histograms.adjust_ranges, expand=-1)
            ),
            selection.addAction(
                "Move colour range right", QKeySequence("Ctrl+Right"), partial(self.histograms.adjust_ranges, shift=1)
            ),
            selection.addAction(
                "Move colour range left", QKeySequence("Ctrl+Left"), partial(self.histograms.adjust_ranges, shift=-1)
            ),
        )
        selection.addSeparator()
        self.accept_action = QAction("&Accept", self)
        self.accept_action.setShortcuts([QKeySequence("Return"), QKeySequence("Enter")])
        self.accept_action.triggered.connect(self._accept)
        self.exclude_action = QAction("E&xclude", self)
        self.exclude_action.setShortcuts([QKeySequence("Shift+Return"), QKeySequence("Shift+Enter")])
        self.exclude_action.setStatusTip("Commit the preview as an excluded region.")
        self.exclude_action.triggered.connect(lambda: self._accept(excluded=True))
        self.remove_action = selection.addAction("&Delete", QKeySequence("Delete"), self._remove)
        self.cancel_action = selection.addAction("&Cancel", QKeySequence("Escape"), self._cancel)
        selection.insertAction(self.remove_action, self.accept_action)
        selection.insertAction(self.remove_action, self.exclude_action)

        help_menu = menu_bar.addMenu("&Help")
        help_menu.addAction("&User Guide", QKeySequence.StandardKey.HelpContents, self._open_user_guide)
        about = help_menu.addAction("&About Stoner Image", self._show_about)
        about.setMenuRole(QAction.MenuRole.NoRole)

        self.controls.dilate.setDefaultAction(self.dilate_action)
        self.controls.erode.setDefaultAction(self.erode_action)
        self.controls.accept.setDefaultAction(self.accept_action)
        self.controls.exclude.setDefaultAction(self.exclude_action)
        self.controls.remove.setDefaultAction(self.remove_action)
        self.controls.cancel.setDefaultAction(self.cancel_action)
        self.controls.set_annotation_actions(
            self.dimension_action, self.scale_bar_action, self.remove_annotation_action
        )

    def _open_user_guide(self) -> None:
        """Open the bundled Windows user guide or its online counterpart."""
        if sys.platform == "win32" and USER_GUIDE_FILE.is_file():
            try:
                # The Windows file association opens the fixed, bundled CHM.
                os.startfile(USER_GUIDE_FILE)  # nosec B606
                return
            except OSError:
                pass
        if not QDesktopServices.openUrl(QUrl(USER_GUIDE_URL)):
            QMessageBox.warning(self, "User Guide", f"Could not open the User Guide. Visit {USER_GUIDE_URL}.")

    def _show_about(self) -> None:
        """Show the installed version, copyright and licence."""
        package = distribution("stoner-image")
        licence = package.read_text("licenses/LICENSE")
        if licence is None:
            # Editable installs made before the licence was packaged can use the checkout.
            checkout = Path(__file__).resolve().parents[2]
            licence_path = checkout / "LICENSE"
            if (checkout / "pyproject.toml").is_file() and licence_path.is_file():
                licence = licence_path.read_text(encoding="utf-8")

        dialog = QDialog(self)
        dialog.setWindowTitle("About Stoner Image")
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        identity = QLabel(f"<b>Stoner Image</b><br>Version {escape(package.version)}")
        logo = QLabel()
        logo.setAccessibleName("Stoner Image logo")
        logo.setPixmap(QIcon(str(APP_ICON)).pixmap(QSize(48, 48), dialog.devicePixelRatioF()))
        header = QHBoxLayout()
        header.addWidget(identity, stretch=1, alignment=Qt.AlignmentFlag.AlignTop)
        header.addWidget(logo, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
        details = QLabel('Copyright © 2026 University of Leeds<br><a href="license">MIT License</a>')
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        licence_view = QPlainTextEdit()
        licence_view.setReadOnly(True)
        licence_view.setMinimumSize(420, 240)
        licence_view.setPlainText(licence or "The MIT License file is missing from this installation.")
        licence_view.hide()

        def show_licence(_link: str) -> None:
            """Reveal the selectable licence text without opening a browser."""
            licence_view.show()
            dialog.adjustSize()

        details.linkActivated.connect(show_licence)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(dialog.reject)
        layout = QVBoxLayout(dialog)
        layout.addLayout(header)
        layout.addSpacing(8)
        layout.addWidget(details)
        layout.addWidget(licence_view)
        layout.addWidget(close)
        dialog.open()

    def _open_preferences(self) -> None:
        """Open the preferences dialog with the current settings."""
        dialog = PreferencesDialog(
            self._appearance,
            self,
            font_size=font_size_preference(self._settings),
            length_unit=self.controls.scale.unit,
            colours=image_colour_preferences(self._settings),
            annotation_font=annotation_font_preferences(self._settings),
        )
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.accepted.connect(
            lambda: self._save_preferences(
                dialog.theme.currentData(),
                dialog.font_size.currentData(),
                dialog.length_unit.currentData(),
                dialog.colours,
                (dialog.annotation_font_family.currentData(), dialog.annotation_font_size.value()),
            )
        )
        dialog.open()

    def _save_preferences(
        self, mode: str, font_size: int, length_unit: str, colours: dict[str, str], annotation_font: tuple[str, int]
    ) -> None:
        """Save preferences and apply live appearance and measurement settings."""
        self._settings.setValue("appearance", mode)
        self._settings.setValue("font_size", font_size)
        self._settings.setValue("length_unit", length_unit)
        for role, colour in colours.items():
            self._settings.setValue(f"colours/{role}", colour)
        self._settings.setValue("annotations/font_family", annotation_font[0])
        self._settings.setValue("annotations/font_size", annotation_font[1])
        self._settings.sync()
        self._apply_appearance(mode)
        self.controls.scale.set_unit(LENGTH_UNITS[length_unit])
        self.image.set_image_colours(colours)
        self.image.annotation_layer.set_label_font(*annotation_font)
        self._update_totals()
        self._sync_preview()

    def _apply_appearance(self, mode: str) -> None:
        """Apply the chosen colour scheme, style and palette."""
        self._appearance = mode
        QApplication.styleHints().setColorScheme(THEME_MODES[mode])
        style = self._platform_style if mode == "system" else "fusion"
        if QApplication.style().objectName() != style:
            QApplication.setStyle(style)
        palette = QPalette() if mode == "system" else application_palette(mode == "dark")
        QApplication.setPalette(palette)
        if self._menu_font_size:
            # Switching styles can restore the platform's separate menu fonts.
            for menu_class in ("QMenuBar", "QMenu"):
                font = QApplication.font(menu_class)
                font.setPointSize(self._menu_font_size)
                QApplication.setFont(font, menu_class)
        self._update_plot_colors()

    def _update_plot_colors(self) -> None:
        """Update the image and histogram colours for the active theme."""
        dark = self._appearance == "dark" or (
            self._appearance == "system" and QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        )
        self.image.set_dark_mode(dark)
        self.histograms.set_dark_mode(dark)
        self.controls.curves.set_dark_mode(dark)

    def _connect_controls(self) -> None:
        """Connect source, selection, display and calibration signals."""
        QApplication.clipboard().dataChanged.connect(self._update_paste_action)
        QApplication.instance().focusChanged.connect(self._display_focus_changed)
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
        self.image.flood_selected.connect(self._flood_selection)
        self.image.brush_stroke.connect(self._paint_selection)
        self.image.polygon_drawing_changed.connect(self._sync_preview)
        self.image.calibration_anchor_set.connect(self._prompt_calibration_endpoint)
        self.image.calibration_line_measured.connect(self._enter_calibration_length)
        self.image.annotation_anchor_set.connect(self._prompt_dimension_endpoint)
        self.image.dimension_endpoints_set.connect(self._prompt_dimension_offset)
        self.image.annotation_placed.connect(self._annotation_placed)
        self.image.annotation_removed.connect(self._annotation_removed)
        self.controls.selection_tool.changed.connect(self._update_selection_tool)
        self.controls.brush_diameter.currentIndexChanged.connect(self._update_brush_outline)
        self._update_brush_outline()
        self.controls.display_changed.connect(self._render_image)
        self.controls.auto_colour_button.clicked.connect(self._auto_correct_colour)
        self.controls.reset_display_button.clicked.connect(self._reset_display)
        self.controls.scale.valueChanged.connect(self._update_totals)
        self._preview_timer = QTimer(self, singleShot=True, interval=16)
        self._preview_timer.timeout.connect(self._update_preview)
        self.histograms.ranges_changed.connect(self._queue_preview)

    def _update_devices(self) -> None:
        """Refresh the source panel's list of cameras."""
        self.sources.update_cameras(self.camera.devices())

    def _open_dialog(self) -> None:
        """Prompt for a saved image and open the chosen file."""
        if path := self.sources.open_dialog():
            self.open_image(path)

    def _update_paste_action(self) -> None:
        """Enable image pasting when the clipboard contains an image."""
        data = QApplication.clipboard().mimeData()
        self.paste_action.setEnabled(data is not None and data.hasImage())

    def _copy_image(self, *, with_selection: bool = False) -> None:
        """Copy the current image, optionally with selection overlays."""
        rgb = self.image.displayed_pixels(with_selection=with_selection)
        if rgb is not None:
            QApplication.clipboard().setImage(rgb_to_image(rgb))
            message = "Copied image with selection." if with_selection else "Copied image."
            self.statusBar().showMessage(message, 4000)

    def _copy_with_selection(self) -> None:
        """Copy the displayed image and selection overlays."""
        self._copy_image(with_selection=True)

    def _paste_image(self) -> None:
        """Start a fresh measurement from the clipboard image."""
        image = QApplication.clipboard().image()
        if not image.isNull() and self._can_change_source():
            self._path = None
            self.controls.reset_display()
            self._set_still(image_to_rgb(image), "Clipboard image")

    def open_image(self, filename: str) -> None:
        """Open a saved image with the orientation specified by its metadata.

        Args:
            filename (str):
                Path to the image to open.
        """
        path = Path(filename).resolve()
        if path == self._path:
            return
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self.statusBar().showMessage(f"Could not open {path.name}. {reader.errorString()}", 8000)
        elif self._can_change_source():
            self._set_still(image_to_rgb(image), path.name)
            self._path = path

    def _can_change_source(self) -> bool:
        """Check whether the current source and selections can be replaced."""
        model = self.measurement
        if model is None or not (model.regions or model.draft or self.image.annotation_layer.annotations):
            return True
        choice = QMessageBox.question(
            self,
            "Change image",
            "Open the new source and discard the selections and annotations on this image?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return choice == QMessageBox.StandardButton.Yes

    def _start_live(self) -> None:
        """Switch the display to the selected camera's live feed."""
        device = self.sources.camera.currentData()
        if device is None or not self._can_change_source():
            return
        self._preview_timer.stop()
        self._path = None
        self.measurement = None
        self._frame = None
        self._colour_correction = None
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
        """Render an incoming frame while live capture is active."""
        if not self._live or self._live_paused:
            return
        fit = self._frame is None or rgb.shape != self._frame.shape
        self._frame = rgb
        self._render_image(fit=fit, refresh_histogram=False)
        if fit:
            self.sources.capture.setEnabled(True)
            self.copy_action.setEnabled(True)
            self.statusBar().showMessage("Capture a frame to begin measuring.")
            self._display_focus_changed(None, QApplication.focusWidget())

    def _display_focus_changed(self, _previous: QWidget | None, focused: QWidget | None) -> None:
        """Hold the latest live frame while focus is within the display controls."""
        if not self._live or self._frame is None:
            return
        paused = focused is not None and self.controls.display_adjustments.isAncestorOf(focused)
        if paused == self._live_paused:
            return
        self._live_paused = paused
        message = "Live preview paused while adjusting display." if paused else "Capture a frame to begin measuring."
        self.statusBar().showMessage(message)
        self.camera.set_paused(paused)

    def _capture(self) -> None:
        """Freeze the current camera frame for measurement."""
        if self._live and self._frame is not None:
            self._set_still(self._frame, "Captured frame")

    def _camera_failed(self, description: str) -> None:
        """Stop the failed feed and retain its latest frame when available."""
        if not self._live:
            return
        if self._frame is not None:
            self._capture()
        else:
            self._stop_live()
            self.source_caption.setText("Camera unavailable")
        self.statusBar().showMessage(f"Camera error. {description}", 8000)

    def _stop_live(self) -> None:
        """Stop the camera and disable capture."""
        self._live = False
        self._live_paused = False
        self.camera.stop()
        self.sources.capture.setEnabled(False)

    def _set_still(self, rgb: NDArray[np.uint8], name: str) -> None:
        """Replace the current source with a still image for measurement.

        Args:
            rgb (NDArray[np.uint8]):
                Source image with red, green and blue on the last axis.
            name (str):
                Source name to show above the image.
        """
        self._preview_timer.stop()
        self._stop_live()
        self.image.clear_image()
        self._frame = rgb
        self._colour_correction = None
        self.measurement = Measurement(self._adjusted_frame(rgb))
        height, width = rgb.shape[:2]
        self.source_caption.setText(f"{name}  ·  {width:,} × {height:,} px")
        self._show_measurement(self.measurement, fit=True)
        self.save_action.setEnabled(True)
        self.copy_action.setEnabled(True)
        self.statusBar().showMessage("Choose a point or draw an ROI to start a selection.", 5000)

    def _save_image(self) -> None:
        """Save the adjusted image and opaque annotations to a PNG."""
        model = self.measurement
        if model is None:
            return
        dialog = QFileDialog(self, "Save image", str(self.sources.root_path), "PNG image (*.png)")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("png")
        dialog.selectFile("microscope.png")
        if not dialog.exec():
            return
        (path,) = dialog.selectedFiles()
        image = rgb_to_image(model.rgb, alpha=model.selection_alpha())
        self.image.annotation_layer.composite(image)
        image.setText("SelectedPixels", str(model.pixel_count))
        scale = self.controls.scale.value()
        area = model.area(scale)
        if area is not None:
            unit = self.controls.scale.unit
            image.setText("LengthUnit", unit.symbol)
            image.setText("ScalePxPerUnit", str(scale))
            image.setText("SelectedArea", str(area))
            image.setText("ScalePxPerCm", str(scale / unit.centimetres))
            image.setText("SelectedAreaCm2", str(area * unit.centimetres**2))
        if image.save(path, "PNG"):
            self.statusBar().showMessage(f"Saved {path}", 5000)
        else:
            self.statusBar().showMessage(f"Could not save {path}", 8000)

    def _render_image(
        self,
        *,
        fit: bool = False,
        refresh_histogram: bool = True,
        preserve_trial: bool = False,
    ) -> None:
        """Render the adjusted source frame and update its histograms."""
        if self._frame is None:
            return
        rgb = self._adjusted_frame(self._frame)
        if model := self.measurement:
            if self._preview_timer.isActive():
                self._preview_timer.stop()
                model.update_bounds(self.histograms.bounds())
            model.replace_pixels(rgb, preserve_trial=preserve_trial)
            self._show_measurement(model, fit=fit)
            return

        self.image.show_rgb(rgb, fit=fit)
        now = monotonic()
        if refresh_histogram or now - self._last_histogram >= 0.3:
            self._last_histogram = now
            self.histograms.set_counts(channel_histograms(rgb, greyscale(rgb)))

    def _show_measurement(self, model: Measurement, *, fit: bool = False) -> None:
        """Present the image, histograms and selection from the same model."""
        self.image.show_rgb(model.rgb, fit=fit)
        self.histograms.set_counts(channel_histograms(model.rgb, model.grey))
        self._refresh_selection()

    def _adjusted_frame(self, rgb: NDArray[np.uint8]) -> NDArray[np.uint8]:
        """Apply automatic correction followed by the manual display adjustments."""
        if self._colour_correction is not None:
            rgb = self._colour_correction.apply(rgb)
        controls = self.controls
        adjusted = adjust_display(
            rgb,
            brightness=controls.brightness.value(),
            contrast=controls.contrast.value(),
            hue=controls.hue.value(),
            saturation=controls.saturation.value(),
            colour_balance=(
                controls.cyan_red.value(),
                controls.magenta_green.value(),
                controls.yellow_blue.value(),
            ),
        )
        table = controls.curves.table
        return adjusted if table is None else table[adjusted, np.arange(3)]

    def _auto_correct_colour(self) -> None:
        """Fit a correction from the trial and apply it to the whole image."""
        model, frame = self.measurement, self._frame
        if model is None or frame is None:
            return
        if self._preview_timer.isActive():
            self._preview_timer.stop()
            self._update_preview()
        if model.draft is None:
            return
        correction = ColourCorrection.from_sample(frame[model.draft.mask])
        if correction is None:
            self.statusBar().showMessage("The trial selection has no colour variation.", 5000)
            return
        self._colour_correction = correction
        self._render_image(preserve_trial=True)
        self.statusBar().showMessage("Applied colour correction to the whole image.", 5000)

    def _reset_display(self) -> None:
        """Clear the automatic correction and reset manual adjustments."""
        had_correction = self._colour_correction is not None
        self._colour_correction = None
        if self.controls.reset_display() or had_correction:
            self._render_image(preserve_trial=had_correction)

    def _begin_calibration(self) -> None:
        """Arm the two-point tool for a known linear feature."""
        self.image.begin_calibration()
        self.image.setFocus(Qt.FocusReason.OtherFocusReason)
        self.statusBar().showMessage("Click the start of the feature. Esc cancels.")
        self._sync_preview()

    def _prompt_calibration_endpoint(self) -> None:
        """Prompt for the second endpoint of the calibration line."""
        self.statusBar().showMessage("Click the other end of the feature. Esc cancels.")

    def _calibrate_image_width(self) -> None:
        """Use the physical width of the whole image to set the scale."""
        if model := self.measurement:
            self._enter_calibration_length(model.rgb.shape[1], full_width=True)

    def _enter_calibration_length(self, pixel_length: float, *, full_width: bool = False) -> None:
        """Prompt for the physical length of the calibration line or image width."""
        model = self.measurement
        scale = self.controls.scale
        limits = (10 ** -scale.decimals(), scale.maximum())
        dialog = LinearCalibrationDialog(pixel_length, limits, self, unit=scale.unit, full_width=full_width)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        def finish(result: int) -> None:
            """Apply an accepted calibration to the same measurement."""
            if self.measurement is not model:
                return
            if not full_width:
                self._end_calibration()
            if result == QDialog.DialogCode.Accepted:
                scale.setValue(dialog.pixels_per_unit)
                self.statusBar().showMessage(f"Scale set to {scale.value():,.6g} px/{scale.unit.symbol}.", 5000)

        dialog.finished.connect(finish)
        dialog.open()

    def _end_calibration(self) -> None:
        """Finish or cancel the interactive calibration tool."""
        self.image.end_calibration()
        self.statusBar().clearMessage()
        self._sync_preview()

    def _begin_dimension(self) -> None:
        """Arm the dimension tool for the first endpoint."""
        self.image.begin_dimension()
        self._prompt_annotation_placement("Click one end of the dimension. Esc cancels.")

    def _prompt_dimension_endpoint(self) -> None:
        """Ask for the second dimension endpoint."""
        self.statusBar().showMessage("Click the other end of the dimension. Esc cancels.")

    def _prompt_dimension_offset(self) -> None:
        """Explain how to place the dimension once both endpoints are fixed."""
        self.image.setFocus(Qt.FocusReason.OtherFocusReason)
        self.statusBar().showMessage(
            "Press Enter to place on the endpoints, or move and click to offset. Esc cancels."
        )

    def _configure_scale_bar(self) -> None:
        """Prompt for a calibrated length, thickness and optional label."""
        model = self.measurement
        scale = self.controls.scale
        if model is None or not scale.value():
            return
        height, width = model.rgb.shape[:2]
        dialog = ScaleBarDialog(width, height, scale.value(), scale.unit, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        def place() -> None:
            """Arm scale bar placement for the same source after acceptance."""
            if self.measurement is model:
                length = min(max(1, dialog.pixel_length), width)
                self.image.begin_scale_bar(length, dialog.thickness.value(), dialog.show_length.isChecked())
                self._prompt_annotation_placement("Move the bar into position and click to place it. Esc cancels.")

        dialog.accepted.connect(place)
        dialog.open()

    def _prompt_annotation_placement(self, message: str) -> None:
        """Focus the image and show the next instruction for the placement tool."""
        self.image.setFocus(Qt.FocusReason.OtherFocusReason)
        self.statusBar().showMessage(message)
        self._sync_preview()

    def _annotation_placed(self) -> None:
        """Restore selection controls when annotation placement is complete."""
        self.statusBar().showMessage("Annotation placed.", 3000)
        self._sync_preview()

    def _toggle_remove_annotation(self, checked: bool) -> None:
        """Start or cancel removal by the next click on the image."""
        if checked:
            self.image.begin_remove_annotation()
            self._prompt_annotation_placement("Click the image near the annotation to remove. Esc cancels.")
        else:
            self._cancel()

    def _annotation_removed(self) -> None:
        """Restore selection controls after removing the nearest annotation."""
        self.statusBar().showMessage("Annotation removed.", 3000)
        self._sync_preview()

    def _undo_annotation(self) -> None:
        """Remove the most recent annotation and refresh the menu state."""
        self.image.remove_last_annotation()
        self._sync_annotation_actions()

    def _sync_annotation_actions(self) -> None:
        """Enable annotation commands when the source and calibration allow them."""
        ready = self.measurement is not None and not (self.image.calibrating or self.image.annotation_active)
        calibrated = ready and self.controls.scale.value() > 0
        self.dimension_action.setEnabled(calibrated)
        self.scale_bar_action.setEnabled(calibrated)
        can_remove = ready and bool(self.image.annotation_layer.annotations)
        removing = self.image.removing_annotation
        self.remove_annotation_action.setEnabled(can_remove or removing)
        self.remove_annotation_action.setChecked(removing)
        self.undo_annotation_action.setEnabled(can_remove)

    def _select_pixel(self, x: int, y: int) -> None:
        """Start or reopen a trial at the clicked image pixel."""
        if model := self.measurement:
            self._preview_timer.stop()
            model.select((x, y))
            self._refresh_selection()

    def _select_roi(self, roi: ROI) -> None:
        """Start a colour-matching trial from a sampled region."""
        if model := self.measurement:
            if model.select_roi(roi) is None:
                self.statusBar().showMessage("The ROI contains no unselected pixels.", 5000)
                return
            self._preview_timer.stop()
            self._refresh_selection()

    def _select_polygon(self, polygon: Polygon) -> None:
        """Start a geometry-only trial from a polygon outline."""
        if model := self.measurement:
            if model.select_polygon(polygon) is None:
                self.statusBar().showMessage("The polygon encloses no available pixels.", 5000)
                return
            self._preview_timer.stop()
            self._refresh_selection()

    def _flood_selection(self, start: Pixel) -> None:
        """Fill the unclaimed pixels connected to the clicked position."""
        if model := self.measurement:
            self._preview_timer.stop()
            model.update_bounds(self.histograms.bounds())
            model.flood_preview(start)
            self._sync_preview()

    def _paint_selection(self, first: Pixel, last: Pixel, erase: bool) -> None:
        """Paint or erase a segment in the current trial before acceptance."""
        if model := self.measurement:
            if self._preview_timer.isActive():
                self._preview_timer.stop()
                model.update_bounds(self.histograms.bounds())
            model.brush_preview(first, last, self.controls.brush_diameter.currentData(), erase=erase)
            self._sync_preview()

    def _queue_preview(self) -> None:
        """Coalesce consecutive histogram changes into one preview update."""
        if not self._preview_timer.isActive():
            self._preview_timer.start()

    def _update_preview(self) -> None:
        """Recalculate the preview using the visible histogram ranges."""
        if model := self.measurement:
            model.update_bounds(self.histograms.bounds())
            self._sync_preview()

    def _refresh_selection(self) -> None:
        """Refresh the selection plots, tool and measured totals."""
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
        """Set the interactive tool according to the current source and controls."""
        enabled = self.measurement is not None
        self.image.set_selection_tool(self.controls.selection_tool.current_tool if enabled else None)
        self._sync_preview()

    def _update_brush_outline(self) -> None:
        """Use the selected diameter for the on-image brush outline."""
        self.image.set_brush_diameter(self.controls.brush_diameter.currentData())

    def _sync_preview(self) -> None:
        """Synchronise preview text, action availability and overlays."""
        model = self.measurement
        draft = model.draft if model is not None else None
        count = int(np.count_nonzero(draft.mask)) if draft is not None else 0
        drawing_line = self.image.calibrating or self.image.annotation_active
        drawing_polygon = self.image.drawing_polygon
        idle = not (drawing_line or drawing_polygon)
        can_modify_preview = bool(count) and idle
        can_morph = can_modify_preview and draft is not None and draft.seed is not None
        self.close_polygon_action.setEnabled(self.image.can_close_polygon)
        self.calibrate_action.setEnabled(model is not None and not drawing_line)
        self.image_width_action.setEnabled(self.calibrate_action.isEnabled())
        self._sync_annotation_actions()
        self.controls.scale.setEnabled(not self.image.annotation_active)
        self.controls.set_selection_enabled(model is not None and not drawing_line)
        self.controls.auto_colour_button.setEnabled(idle and count > 1)
        self.accept_action.setEnabled(can_modify_preview)
        self.exclude_action.setEnabled(can_modify_preview)
        self.dilate_action.setEnabled(can_morph)
        self.erode_action.setEnabled(can_morph)
        for action in self._colour_range_actions:
            action.setEnabled(idle and draft is not None and draft.bounds is not None)
        self.fill_action.setEnabled(can_modify_preview)
        self.remove_action.setEnabled(draft is not None and idle)
        self.cancel_action.setEnabled(draft is not None or not idle)
        self.copy_overlay_action.setEnabled(model is not None and bool(count or model.regions))
        self.controls.preview.setText(self._preview_text(draft, count))
        self.image.show_regions(model)

    def _preview_text(self, draft: Draft | None, count: int) -> str:
        """Describe the current preview or how to start one."""
        tool = self.controls.selection_tool.current_tool
        if self.image.drawing_polygon:
            return "Click vertices. Close with C or click the first vertex."
        if draft is not None:
            if tool == "eraser":
                hint = "Drag to erase pixels from the trial."
            elif draft.seed is None:
                hint = "Press Enter to include or Shift+Enter to exclude."
            elif count:
                hint = "Adjust the histogram ranges to refine the match."
            else:
                hint = "Adjust the histogram ranges or choose a new seed."
            return f"{count:,} px in preview\n{hint}"
        if self._live:
            return "Capture a frame to measure."
        if self.measurement is not None:
            prompts = {
                "polygon": "Click along the outline to draw a polygon.",
                "flood": "Click an unselected pixel to fill the connected space.",
                "brush": "Drag over the image to paint a trial selection.",
                "eraser": "Start a trial selection, then drag to erase pixels.",
                "rectangle": "Drag over a representative patch of film.",
                "ellipse": "Drag over a representative patch of film.",
            }
            return prompts.get(tool, "Select a film pixel to begin.")
        return "Select a film pixel to begin."

    def _morph_preview(self, *, dilate: bool) -> None:
        """Grow or shrink the active colour-matching preview."""
        if model := self.measurement:
            self._preview_timer.stop()
            model.update_bounds(self.histograms.bounds())
            model.morph_preview(dilate=dilate)
            self._sync_preview()

    def _accept(self, *, excluded: bool = False) -> None:
        """Commit the current trial as an included or excluded region."""
        if model := self.measurement:
            self._preview_timer.stop()
            model.update_bounds(self.histograms.bounds())
            if model.accept(excluded=excluded):
                self._refresh_selection()
                if excluded:
                    self.statusBar().showMessage("Region excluded from the area total.", 5000)
                else:
                    self.statusBar().clearMessage()
            else:
                self._sync_preview()

    def _fill_preview(self) -> None:
        """Fill the holes in the current trial without committing it."""
        if model := self.measurement:
            self._preview_timer.stop()
            model.update_bounds(self.histograms.bounds())
            model.fill_preview()
            self._sync_preview()

    def _remove(self) -> None:
        """Remove the selected region or discard the current trial."""
        if model := self.measurement:
            self._preview_timer.stop()
            model.remove()
            self._refresh_selection()

    def _cancel(self) -> None:
        """Cancel the active annotation, calibration, polygon outline or trial."""
        if self.image.annotation_active:
            self.image.end_annotation()
            self.statusBar().clearMessage()
            self._sync_preview()
            return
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
        """Show the included pixel count and calibrated area."""
        model = self.measurement
        pixels = model.pixel_count if model is not None else 0
        scale = self.controls.scale
        value = scale.value()
        self.image.annotation_layer.set_calibration(value, scale.unit.symbol)
        self._sync_annotation_actions()
        area = model.area(value) if model is not None else (0.0 if value else None)
        self.controls.pixels.setText(f"{pixels:,} px")
        if area is not None:
            self.controls.area.setText(f"{area:,.6g} {scale.unit.symbol}²")
        else:
            self.controls.area.setText("Set a scale to calculate area")

    def closeEvent(self, event) -> None:
        """Stop capture and preview updates before closing the window.

        Args:
            event (QCloseEvent):
                Qt close event forwarded to the main window.
        """
        self._stop_live()
        self._preview_timer.stop()
        self.image.close()
        self.histograms.close()
        self.controls.curves.close()
        super().closeEvent(event)


def main(argv: list[str] | None = None) -> int:
    """Run the application or open a microscope image from the command line.

    Args:
        argv (list[str] | None):
            Arguments without the programme name. Use the process arguments if omitted.

    Returns:
        (int):
            Exit status returned by the Qt event loop.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="path to a saved microscope image")
    parser.add_argument("--version", action="version", version=version("stoner-image"))
    args = parser.parse_args(argv)
    if sys.platform == "win32":
        from ctypes import OleDLL

        OleDLL("shell32").SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        plugins = Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))
        if (plugins / "multimedia" / "windowsmediaplugin.dll").is_file():
            os.environ.setdefault("QT_MEDIA_BACKEND", "windows")
    application = QApplication([parser.prog])
    application.setWindowIcon(QIcon(str(APP_ICON)))
    settings = QSettings(*SETTINGS_ID)
    if font_size := font_size_preference(settings):
        font = application.font()
        font.setPointSize(font_size)
        application.setFont(font)
    window = MainWindow(settings=settings)
    if args.image:
        window.open_image(args.image)
    window.show()
    return application.exec()
