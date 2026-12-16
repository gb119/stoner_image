"""Build the source browser, calibration dialog and measurement controls.

These widgets present the application's inputs and emit signals for changes to
the source, calibration, selection tools and display adjustments.
"""

from pathlib import Path

from PyQt6.QtCore import QDir, QEvent, QPointF, QRectF, QSignalBlocker, QSize, QStandardPaths, Qt, pyqtSignal
from PyQt6.QtGui import QFileSystemModel, QIcon, QImageReader, QPainter, QPen, QPixmap, QPolygonF
from PyQt6.QtMultimedia import QCameraDevice
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QTabWidget,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .curves import CurvePlot
from .viewer import SelectionTool

SELECTION_TOOLS = (
    (None, "Point"),
    ("rectangle", "Rectangle ROI"),
    ("ellipse", "Ellipse ROI"),
    ("polygon", "Polygon"),
)


def _image_patterns() -> list[str]:
    """List filename patterns for the image formats supported by Qt."""
    return sorted(f"*.{bytes(fmt).decode('ascii')}" for fmt in QImageReader.supportedImageFormats())


class SourcePanel(QWidget):
    """Choose a microscope camera or browse a folder for saved images.

    The browser starts in the system Pictures directory when it is available.

    Attributes:
        image_chosen (pyqtSignal):
            Emits the path of an image selected from the browser.
        live_requested (pyqtSignal):
            Emitted when the user asks to start the live feed.
        capture_requested (pyqtSignal):
            Emitted when the user asks to capture the current frame.
        camera (QComboBox):
            Available camera names with their device descriptors.
        live (QPushButton):
            Start-live-feed button.
        capture (QPushButton):
            Capture-frame button.
        file_model (QFileSystemModel):
            Model for browsing supported image formats.
        tree (QTreeView):
            Folder and image browser.
        folder (QLabel):
            Name of the currently browsed folder.
        root_path (Path):
            Directory displayed by the browser.
    """

    image_chosen = pyqtSignal(str)
    live_requested = pyqtSignal()
    capture_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.camera = QComboBox()
        self.camera.setAccessibleName("Camera")
        self.camera.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.camera.setMinimumContentsLength(12)
        self.live = QPushButton("Start live feed")
        self.capture = QPushButton("Capture frame")
        self.live.clicked.connect(self.live_requested)
        self.capture.clicked.connect(self.capture_requested)
        self.capture.setEnabled(False)

        self.file_model = QFileSystemModel(self)
        self.file_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot)
        self.file_model.setNameFilters(_image_patterns())
        self.file_model.setNameFilterDisables(False)
        self.tree = QTreeView()
        self.tree.setModel(self.file_model)
        self.tree.setHeaderHidden(True)
        for column in range(1, self.file_model.columnCount()):
            self.tree.hideColumn(column)
        self.tree.clicked.connect(self._select_file)
        self.tree.activated.connect(self._select_file)
        self.folder = QLabel()
        self.folder.setWordWrap(True)
        self.folder.setTextFormat(Qt.TextFormat.PlainText)
        browse = QPushButton("Choose folder…")
        browse.clicked.connect(self._browse_folder)
        pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        self.root_path = Path(pictures) if pictures and Path(pictures).is_dir() else Path.home()
        self.set_root(self.root_path)

        camera_group = QGroupBox("Live camera")
        camera_layout = QVBoxLayout(camera_group)
        camera_layout.addWidget(self.camera)
        camera_layout.addWidget(self.live)
        camera_layout.addWidget(self.capture)
        files_group = QGroupBox("Saved images")
        files_layout = QVBoxLayout(files_group)
        files_layout.addWidget(browse)
        files_layout.addWidget(self.folder)
        files_layout.addWidget(self.tree)
        layout = QVBoxLayout(self)
        layout.addWidget(camera_group)
        layout.addWidget(files_group, stretch=1)

    def update_cameras(self, devices: list[QCameraDevice]) -> None:
        """Populate the camera selector and retain its selection when possible.

        Args:
            devices (list[QCameraDevice]):
                Video inputs available to the capture interface.
        """
        old = self.camera.currentData()
        self.camera.clear()
        selected_id = old.id() if old is not None else None
        for device in devices:
            self.camera.addItem(device.description(), device)
            preferred = device.isDefault() if selected_id is None else selected_id == device.id()
            if preferred:
                self.camera.setCurrentIndex(self.camera.count() - 1)
        if not devices:
            self.camera.addItem("No camera detected")
        self.live.setEnabled(bool(devices))
        self.camera.setEnabled(bool(devices))

    def set_root(self, path: Path) -> None:
        """Set the directory displayed by the image browser.

        Args:
            path (Path):
                Directory to use as the browser root.
        """
        self.root_path = path
        self.folder.setText(path.name or str(path))
        self.folder.setToolTip(str(path))
        self.tree.setRootIndex(self.file_model.setRootPath(str(path)))

    def open_dialog(self) -> str:
        """Prompt for an image file in the current source directory.

        Returns:
            (str):
                The selected filename, or an empty string if cancelled.
        """
        filter_text = "Images (" + " ".join(_image_patterns()) + ");;All files (*)"
        path, _ = QFileDialog.getOpenFileName(self, "Open microscope image", str(self.root_path), filter_text)
        return path

    def _browse_folder(self) -> None:
        """Prompt for a new directory to show in the file browser."""
        folder = QFileDialog.getExistingDirectory(self, "Choose image folder", str(self.root_path))
        if folder:
            self.set_root(Path(folder))

    def _select_file(self, index) -> None:
        """Emit the selected path if the model index identifies a file."""
        if index.isValid() and not self.file_model.isDir(index):
            self.image_chosen.emit(self.file_model.filePath(index))


class LinearCalibrationDialog(QDialog):
    """Convert a measured image length to a scale using a known length.

    Args:
        pixel_length (float):
            Distance between the marked endpoints in image pixels.
        scale_range (tuple[float, float]):
            Minimum and maximum permitted scale in pixels per centimetre.
        parent (QWidget):
            Widget that owns the dialog.

    Attributes:
        length (QDoubleSpinBox):
            Physical feature length in centimetres.
        buttons (QDialogButtonBox):
            Accept and cancel controls. Acceptance requires a valid scale.
        pixels_per_centimetre (float):
            Scale calculated from the marked endpoints and entered length.
    """

    def __init__(self, pixel_length: float, scale_range: tuple[float, float], parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Calibrate from Linear Feature")
        self._pixel_length = pixel_length
        self._scale_range = scale_range
        self.length = QDoubleSpinBox()
        self.length.setDecimals(10)
        self.length.setRange(0, pixel_length / scale_range[0])
        self.length.setSingleStep(0.1)
        self.length.setSuffix(" cm")
        self.length.setSpecialValueText("Enter length")
        self._scale_label = QLabel()
        self._scale_label.setWordWrap(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.length.valueChanged.connect(self._update_scale)
        form = QFormLayout()
        form.addRow("Image length", QLabel(f"{pixel_length:,.6g} px"))
        form.addRow("&Known length", self.length)
        form.addRow("Calculated scale", self._scale_label)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.buttons)
        self.length.setFocus()
        self._update_scale()

    @property
    def pixels_per_centimetre(self) -> float:
        """Calculate the image scale from the entered length.

        Returns:
            (float):
                Pixels per centimetre, or zero until a length is given.
        """
        length = self.length.value()
        return self._pixel_length / length if length else 0

    def _update_scale(self) -> None:
        """Preview the scale and enable acceptance when it is valid."""
        scale = self.pixels_per_centimetre
        low, high = self._scale_range
        valid = low <= scale <= high
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(valid)
        if valid:
            self._scale_label.setText(f"{scale:,.6g} px/cm")
        elif scale:
            self._scale_label.setText("Use a length within the scale widget’s range.")
        else:
            self._scale_label.clear()


class SelectionToolbar(QWidget):
    """Present mutually exclusive selection tools as labelled icon buttons.

    Attributes:
        changed (pyqtSignal):
            Emitted when a different tool is selected.
        current_tool (SelectionTool | None):
            The active outline tool, or ``None`` for the point tool.
    """

    changed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setAccessibleName("Selection tools")
        self._buttons = QButtonGroup(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for index, (tool, name) in enumerate(SELECTION_TOOLS):
            button = QToolButton()
            button.setCheckable(True)
            button.setIconSize(QSize(22, 22))
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.setObjectName(tool or "point")
            self._buttons.addButton(button, index)
            layout.addWidget(button)
        layout.addStretch()
        self._buttons.button(0).setChecked(True)
        self._buttons.idToggled.connect(self._tool_toggled)
        self._update_icons()

    @property
    def current_tool(self) -> SelectionTool | None:
        """Identify the tool selected in the toolbar.

        Returns:
            (SelectionTool | None):
                The selected outline tool, or ``None`` for the point tool.
        """
        return SELECTION_TOOLS[self._buttons.checkedId()][0]

    def _tool_toggled(self, _index: int, checked: bool) -> None:
        """Emit a change when the next tool becomes checked."""
        if checked:
            self.changed.emit()

    def _update_icons(self) -> None:
        """Draw the tool symbols using the current palette."""
        for index, (tool, _) in enumerate(SELECTION_TOOLS):
            pixmap = QPixmap(44, 44)
            pixmap.setDevicePixelRatio(2)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(self.palette().buttonText().color(), 1.5))
            if tool is None:
                painter.drawEllipse(QRectF(6, 6, 10, 10))
                painter.drawLine(11, 2, 11, 20)
                painter.drawLine(2, 11, 20, 11)
            elif tool == "rectangle":
                painter.drawRect(QRectF(3, 5, 16, 12))
            elif tool == "ellipse":
                painter.drawEllipse(QRectF(3, 5, 16, 12))
            else:
                painter.drawPolygon(
                    QPolygonF([QPointF(3, 7), QPointF(13, 3), QPointF(19, 10), QPointF(16, 18), QPointF(5, 17)])
                )
            painter.end()
            self._buttons.button(index).setIcon(QIcon(pixmap))

    def changeEvent(self, event: QEvent) -> None:
        """Refresh the tool icons when Qt changes the palette.

        Args:
            event (QEvent):
                Widget change event.
        """
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._update_icons()


class ControlsPanel(QWidget):
    """Present display adjustments, selection controls and measured totals.

    Attributes:
        display_changed (pyqtSignal):
            Emitted when an individual adjustment slider changes.
        brightness (QSlider):
            Brightness control.
        contrast (QSlider):
            Contrast control.
        hue (QSlider):
            Hue rotation in degrees.
        saturation (QSlider):
            Saturation control.
        cyan_red (QSlider):
            Red channel gain control.
        magenta_green (QSlider):
            Green channel gain control.
        yellow_blue (QSlider):
            Blue channel gain control.
        scale (QDoubleSpinBox):
            Image calibration in pixels per centimetre.
        pixels (QLabel):
            Number of included pixels.
        area (QLabel):
            Calibrated area or guidance to enter a scale.
        selection_tool (SelectionToolbar):
            Point, rectangle, ellipse or polygon tool selector.
        preview (QLabel):
            Trial pixel count and selection guidance.
        dilate (QToolButton):
            Grow the current colour preview.
        erode (QToolButton):
            Shrink the current colour preview.
        accept (QToolButton):
            Commit the preview as an included region.
        exclude (QToolButton):
            Commit the preview as an excluded region.
        remove (QToolButton):
            Remove the region being edited or discard the preview.
        cancel (QToolButton):
            Cancel the active selection or calibration action.
        display_tabs (QTabWidget):
            Tone, hue and saturation, colour balance and curves tabs.
        curves (CurvePlot):
            Transfer-curve editor for the shared value and RGB channels.
        auto_colour_button (QPushButton):
            Fit automatic colour correction to the trial selection.
        reset_display_button (QPushButton):
            Reset manual and automatic display adjustments.
    """

    display_changed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.brightness = self._slider("Brightness")
        self.contrast = self._slider("Contrast")
        self.hue = self._slider("Hue", limit=180, unit="°")
        self.saturation = self._slider("Saturation")
        self.cyan_red = self._slider("Cyan / Red")
        self.magenta_green = self._slider("Magenta / Green")
        self.yellow_blue = self._slider("Yellow / Blue")
        self.scale = QDoubleSpinBox()
        self.scale.setAccessibleName("Scale in pixels per centimetre")
        self.scale.setDecimals(2)
        self.scale.setRange(0, 10_000_000_000)
        self.scale.setSingleStep(1)
        self.scale.setSpecialValueText("Uncalibrated")
        self.scale.setKeyboardTracking(False)
        self.scale.setSuffix(" px/cm")
        self.pixels = QLabel("0 px")
        self.area = QLabel("Set a scale to calculate area")
        self.area.setWordWrap(True)
        self.selection_tool = SelectionToolbar()
        self.preview = QLabel("Select a film pixel to begin.")
        self.preview.setWordWrap(True)
        self.dilate = QToolButton()
        self.erode = QToolButton()
        morphology = QHBoxLayout()
        morphology.addWidget(self.dilate)
        morphology.addWidget(self.erode)
        morphology.addStretch()
        self.accept = QToolButton()
        self.exclude = QToolButton()
        self.remove = QToolButton()
        self.cancel = QToolButton()
        buttons = QHBoxLayout()
        for button in (self.accept, self.exclude, self.remove, self.cancel):
            buttons.addWidget(button)
        buttons.addStretch()

        display = QGroupBox("Display adjustments")
        display_layout = QVBoxLayout(display)
        self.display_tabs = QTabWidget()
        tabs = (
            ("Tone", (self.brightness, self.contrast)),
            ("Hue / Saturation", (self.hue, self.saturation)),
            ("Colour balance", (self.cyan_red, self.magenta_green, self.yellow_blue)),
        )
        self._display_sliders = tuple(slider for _, sliders in tabs for slider in sliders)
        for title, sliders in tabs:
            page = QWidget()
            form = QFormLayout(page)
            for slider in sliders:
                form.addRow(f"&{slider.accessibleName()}", slider)
            self.display_tabs.addTab(page, title)

        curves_page = QWidget()
        curves_layout = QVBoxLayout(curves_page)
        self.curves = CurvePlot()
        self.curves.changed.connect(self.display_changed)
        channel = QComboBox()
        channel.setAccessibleName("Curve channel")
        channel.addItems(("Value", "Red", "Green", "Blue"))
        channel.currentIndexChanged.connect(self.curves.set_channel)
        reset_curve = QPushButton("Reset curve")
        reset_curve.clicked.connect(self.curves.reset_curve)
        curve_controls = QHBoxLayout()
        curve_label = QLabel("&Curve")
        curve_label.setBuddy(channel)
        curve_controls.addWidget(curve_label)
        curve_controls.addWidget(channel, stretch=1)
        curve_controls.addWidget(reset_curve)
        curves_layout.addLayout(curve_controls)
        curves_layout.addWidget(self.curves)
        self.display_tabs.addTab(curves_page, "Curves")

        self.auto_colour_button = QPushButton("Auto-colour correct")
        self.auto_colour_button.setToolTip("Use the trial selection to stretch colours across the whole image.")
        self.reset_display_button = QPushButton("Reset display")
        display_layout.addWidget(self.display_tabs)
        display_layout.addWidget(self.auto_colour_button)
        display_layout.addWidget(self.reset_display_button)

        calibration = QGroupBox("Calibration")
        QFormLayout(calibration).addRow("&Scale", self.scale)
        selection = QGroupBox("Selection")
        selection_layout = QVBoxLayout(selection)
        selection_layout.addWidget(self.selection_tool)
        selection_layout.addWidget(self.preview)
        selection_layout.addLayout(morphology)
        selection_layout.addLayout(buttons)
        measurement = QGroupBox("Accepted area")
        measurement_layout = QVBoxLayout(measurement)
        measurement_layout.addWidget(self.pixels)
        measurement_layout.addWidget(self.area)
        layout = QVBoxLayout(self)
        for group in (display, calibration, selection, measurement):
            layout.addWidget(group)
        layout.addStretch()

    def _slider(self, name: str, *, limit: int = 100, unit: str = "") -> QSlider:
        """Build a centred slider with a value tooltip and change signal."""
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-limit, limit)
        slider.setAccessibleName(name)
        slider.valueChanged.connect(lambda value: slider.setToolTip(f"{name} {value:+d}{unit}"))
        slider.valueChanged.connect(self.display_changed)
        slider.setToolTip(f"{name} +0{unit}")
        return slider

    def reset_display(self) -> bool:
        """Reset sliders and curves without emitting a display change.

        Returns:
            (bool):
                Whether at least one adjustment changed.
        """
        changed = any(slider.value() for slider in self._display_sliders)
        with QSignalBlocker(self):
            for slider in self._display_sliders:
                slider.setValue(0)
            curves_changed = self.curves.reset_all()
        return changed or curves_changed
