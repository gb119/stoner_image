"""Build the source browser, calibration dialog and measurement controls.

These widgets present the application's inputs and emit signals for changes to
the source, calibration, selection tools and display adjustments.
"""

import math
from pathlib import Path

from PyQt6.QtCore import QDir, QEvent, QPointF, QRectF, QSignalBlocker, QSize, QStandardPaths, Qt, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QColor,
    QFileSystemModel,
    QIcon,
    QImageReader,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
)
from PyQt6.QtMultimedia import QCameraDevice
from PyQt6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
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
    QSpinBox,
    QTabWidget,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .curves import CurvePlot
from .units import DEFAULT_LENGTH_UNIT, LengthUnit
from .viewer import SelectionTool

SELECTION_TOOLS = (
    (None, "Point"),
    ("rectangle", "Rectangle ROI"),
    ("ellipse", "Ellipse ROI"),
    ("polygon", "Polygon"),
    ("flood", "Flood fill"),
    ("brush", "Brush"),
    ("eraser", "Eraser"),
)
TOOL_ICON_SIZE = 28
BRUSH_DIAMETERS = (1, 3, 5, 11, 21, 41, 81)
BRUSH_ICON_SIZE = 32


def _image_patterns() -> list[str]:
    """List filename patterns for the image formats supported by Qt."""
    return sorted(f"*.{bytes(fmt).decode('ascii')}" for fmt in QImageReader.supportedImageFormats())


class SourcePanel(QWidget):
    """Choose a microscope camera or browse a folder for saved images.

    The browser starts in the system Pictures directory when it is available.

    Keyword Parameters:
        accepted_area (QWidget | None):
            Optional summary to display between the camera and the saved images.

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

    def __init__(self, *, accepted_area: QWidget | None = None) -> None:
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
        if accepted_area is not None:
            layout.addWidget(accepted_area)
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


class _CalibrationSpinBox(QDoubleSpinBox):
    """Show fractional calibration values without trailing zeroes."""

    def textFromValue(self, value: float) -> str:
        """Format the value with the spin box's locale and precision."""
        text = super().textFromValue(value)
        locale = self.locale()
        decimal = locale.decimalPoint()
        if decimal in text:
            return text.rstrip(locale.zeroDigit()).removesuffix(decimal)
        return text


class ScaleSpinBox(_CalibrationSpinBox):
    """Edit the calibrated scale in pixels per selected length unit.

    Args:
        unit (LengthUnit):
            Initial unit used for the denominator of the scale.

    Attributes:
        unit (LengthUnit):
            Current unit used for the denominator of the scale.
    """

    def __init__(self, unit: LengthUnit) -> None:
        super().__init__()
        self.unit = unit
        self.setSpecialValueText("Uncalibrated")
        self.setKeyboardTracking(False)
        self.set_unit(unit)

    def set_unit(self, unit: LengthUnit) -> None:
        """Convert the scale and its limits to a different length unit.

        Args:
            unit (LengthUnit):
                Unit to apply while preserving the physical calibration.
        """
        factor = unit.centimetres / self.unit.centimetres
        value = self.value() * factor
        self.unit = unit
        with QSignalBlocker(self):
            # Use the same physical precision in every unit, including 0.01 px/km.
            self.setDecimals(7 - unit.centimetre_exponent)
            self.setRange(0, 10_000_000_000 * unit.centimetres)
            self.setSingleStep(unit.centimetres)
            self.setSuffix(f" px/{unit.symbol}")
            self.setAccessibleName(f"Scale in pixels per {unit.name}")
            self.setValue(value)


class LinearCalibrationDialog(QDialog):
    """Convert a measured image length to a scale using a known length.

    Args:
        pixel_length (float):
            Distance between the marked endpoints in image pixels.
        scale_range (tuple[float, float]):
            Minimum and maximum permitted scale in pixels per selected unit.
        parent (QWidget):
            Widget that owns the dialog.

    Keyword Parameters:
        unit (LengthUnit):
            Unit in which to enter the known length.
        full_width (bool):
            Prompt for the physical width of the full image.

    Attributes:
        length (QDoubleSpinBox):
            Physical feature length in the selected unit.
        buttons (QDialogButtonBox):
            Accept and cancel controls. Acceptance requires a valid scale.
        pixels_per_unit (float):
            Scale calculated from the marked endpoints and entered length.
    """

    def __init__(
        self,
        pixel_length: float,
        scale_range: tuple[float, float],
        parent: QWidget,
        *,
        unit: LengthUnit = DEFAULT_LENGTH_UNIT,
        full_width: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Set Image Width" if full_width else "Calibrate from Linear Feature")
        self._pixel_length = pixel_length
        self._scale_range = scale_range
        self._unit = unit
        self.length = _CalibrationSpinBox()
        self.length.setDecimals(10 + unit.centimetre_exponent)
        self.length.setRange(0, pixel_length / scale_range[0])
        self.length.setSingleStep(0.1 / unit.centimetres)
        self.length.setSuffix(f" {unit.symbol}")
        self.length.setSpecialValueText("Enter width" if full_width else "Enter length")
        self._scale_label = QLabel()
        self._scale_label.setWordWrap(True)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.length.valueChanged.connect(self._update_scale)
        form = QFormLayout()
        form.addRow("Image width" if full_width else "Image length", QLabel(f"{pixel_length:,.6g} px"))
        form.addRow("&Physical width" if full_width else "&Known length", self.length)
        form.addRow("Calculated scale", self._scale_label)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.buttons)
        self.length.setFocus()
        self._update_scale()

    @property
    def pixels_per_unit(self) -> float:
        """Calculate the image scale from the entered length.

        Returns:
            (float):
                Pixels per selected length unit, or zero until a length is given.
        """
        length = self.length.value()
        return self._pixel_length / length if length else 0

    def _update_scale(self) -> None:
        """Preview the scale and enable acceptance when it is valid."""
        scale = self.pixels_per_unit
        low, high = self._scale_range
        valid = low <= scale <= high
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(valid)
        if valid:
            self._scale_label.setText(f"{scale:,.6g} px/{self._unit.symbol}")
        elif scale:
            self._scale_label.setText("Use a length within the scale widget’s range.")
        else:
            self._scale_label.clear()


class ScaleBarDialog(QDialog):
    """Configure a horizontal scale bar before placing it on the image.

    Args:
        width (int):
            Image width in pixels.
        height (int):
            Image height in pixels.
        pixels_per_unit (float):
            Positive calibration in pixels per selected length unit.
        unit (LengthUnit):
            Physical length unit for the bar.
        parent (QWidget):
            Widget that owns the dialog.

    Attributes:
        length (QDoubleSpinBox):
            Physical length of the bar.
        thickness (QSpinBox):
            Thickness of the horizontal bar in image pixels.
        show_length (QCheckBox):
            Whether to include a label showing the calibrated length.
        pixel_length (float):
            Requested bar length converted to image pixels.
    """

    def __init__(self, width: int, height: int, pixels_per_unit: float, unit: LengthUnit, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Scale Bar")
        self._pixels_per_unit = pixels_per_unit
        self._image_width = width
        self.length = _CalibrationSpinBox()
        self.length.setDecimals(max(3, math.ceil(math.log10(pixels_per_unit)) + 2))
        self.length.setRange(0, width / pixels_per_unit)
        self.length.setSingleStep(1 / pixels_per_unit)
        self.length.setSuffix(f" {unit.symbol}")
        self.length.setValue(min(width, max(2, width / 5)) / pixels_per_unit)
        self.thickness = QSpinBox()
        self.thickness.setRange(1, height)
        self.thickness.setValue(max(2, round(height * 0.007)))
        self.thickness.setSuffix(" px")
        self.show_length = QCheckBox("Show &length on the image")
        self.show_length.setChecked(True)
        self._preview = QLabel()
        self._buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Place Bar")
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        self.length.valueChanged.connect(self._update_length)
        form = QFormLayout()
        form.addRow("&Physical length", self.length)
        form.addRow("Bar &thickness", self.thickness)
        form.addRow(self.show_length)
        form.addRow("Image length", self._preview)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._buttons)
        self._update_length()

    @property
    def pixel_length(self) -> float:
        """Return the bar length in image pixels.

        Returns:
            (float):
                Product of the physical length and the image calibration.
        """
        return self.length.value() * self._pixels_per_unit

    def _update_length(self) -> None:
        """Show the requested pixel length and validate that it fits."""
        length = self.pixel_length
        self._preview.setText(f"{length:,.6g} px")
        valid = length > 0 and length <= self._image_width + 0.005 and length >= 0.995
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(valid)


def _tool_icon_canvas(colour: QColor) -> tuple[QPixmap, QPainter]:
    """Prepare a high-density canvas for an image tool icon.

    Args:
        colour (QColor):
            Foreground colour of the tool symbol.

    Returns:
        (QPixmap):
            Transparent pixmap at twice the toolbar icon's logical size.
        (QPainter):
            Active painter using a 22 by 22 coordinate grid. End painting before using the pixmap.
    """
    pixmap = QPixmap(2 * TOOL_ICON_SIZE, 2 * TOOL_ICON_SIZE)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = TOOL_ICON_SIZE / 22
    painter.scale(scale, scale)
    painter.setPen(QPen(colour, 1.5))
    return pixmap, painter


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
            button.setIconSize(QSize(TOOL_ICON_SIZE, TOOL_ICON_SIZE))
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
            pixmap, painter = _tool_icon_canvas(self.palette().buttonText().color())
            if tool is None:
                painter.drawEllipse(QRectF(6, 6, 10, 10))
                painter.drawLine(11, 2, 11, 20)
                painter.drawLine(2, 11, 20, 11)
            elif tool == "rectangle":
                painter.drawRect(QRectF(3, 5, 16, 12))
            elif tool == "ellipse":
                painter.drawEllipse(QRectF(3, 5, 16, 12))
            elif tool == "polygon":
                painter.drawPolygon(
                    QPolygonF([QPointF(3, 7), QPointF(13, 3), QPointF(19, 10), QPointF(16, 18), QPointF(5, 17)])
                )
            elif tool == "flood":
                painter.drawPolygon(QPolygonF([QPointF(3, 11), QPointF(9, 5), QPointF(15, 11), QPointF(9, 17)]))
                painter.drawLine(3, 11, 15, 11)
                painter.drawLine(9, 5, 9, 2)
                painter.drawEllipse(QRectF(16, 13, 3, 4))
            elif tool == "brush":
                painter.drawLine(10, 12, 18, 4)
                painter.drawPolygon(QPolygonF([QPointF(4, 18), QPointF(6, 11), QPointF(11, 12), QPointF(10, 17)]))
            elif tool == "eraser":
                painter.drawPolygon(QPolygonF([QPointF(3, 13), QPointF(12, 4), QPointF(18, 10), QPointF(9, 19)]))
                painter.drawLine(8, 8, 14, 14)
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


class BrushSizePicker(QComboBox):
    """Choose a brush diameter from contrasting circles of increasing size."""

    def __init__(self) -> None:
        super().__init__()
        self.setAccessibleName("Brush diameter in pixels")
        self.setIconSize(QSize(BRUSH_ICON_SIZE, BRUSH_ICON_SIZE))
        for diameter in BRUSH_DIAMETERS:
            self.addItem("", diameter)
            index = self.count() - 1
            label = f"{diameter} px"
            self.setItemData(index, label, Qt.ItemDataRole.ToolTipRole)
            self.setItemData(index, label, Qt.ItemDataRole.AccessibleTextRole)
        self.setCurrentIndex(self.findData(5))
        self.currentIndexChanged.connect(self._describe_size)
        self._describe_size(self.currentIndex())
        self._update_icons()

    def _describe_size(self, index: int) -> None:
        """Expose the chosen diameter as text for tooltips and assistive tools."""
        label = self.itemData(index, Qt.ItemDataRole.ToolTipRole)
        self.setToolTip(label)
        self.setAccessibleDescription(label)

    def _update_icons(self) -> None:
        """Draw the circles with the active theme's foreground colour."""
        colour = self.palette().color(QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText)
        centre = QPointF(BRUSH_ICON_SIZE / 2, BRUSH_ICON_SIZE / 2)
        for index in range(self.count()):
            pixmap = QPixmap(BRUSH_ICON_SIZE * 2, BRUSH_ICON_SIZE * 2)
            pixmap.setDevicePixelRatio(2)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour)
            # Even visual steps distinguish the smallest brush sizes at menu scale.
            radius = 2 + 2 * index
            painter.drawEllipse(centre, radius, radius)
            painter.end()
            self.setItemIcon(index, QIcon(pixmap))

    def changeEvent(self, event: QEvent) -> None:
        """Refresh the brush previews when the application palette changes.

        Args:
            event (QEvent):
                Widget change event.
        """
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._update_icons()


class ControlsPanel(QWidget):
    """Present display adjustments, calibration, selection and annotation tools.

    Keyword Parameters:
        length_unit (LengthUnit):
            Initial length unit for calibration and area reporting.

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
        scale (ScaleSpinBox):
            Image calibration in pixels per selected length unit.
        pixels (QLabel):
            Number of included pixels.
        area (QLabel):
            Calibrated area or guidance to enter a scale.
        accepted_area (QGroupBox):
            Area summary that the main window displays alongside the source controls.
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
        add_dimension (QToolButton):
            Start a two-point dimension annotation.
        add_scale_bar (QToolButton):
            Configure and place a scale bar.
        remove_annotation (QToolButton):
            Remove the annotation nearest an image click.
        display_tabs (QTabWidget):
            Tone, hue and saturation, colour balance and curves tabs.
        display_adjustments (QGroupBox):
            Group owning the display controls and their keyboard focus.
        brush_diameter (BrushSizePicker):
            Brush and eraser diameter in image pixels.
        curves (CurvePlot):
            Transfer-curve editor for the shared value and RGB channels.
        auto_colour_button (QPushButton):
            Fit automatic colour correction to the trial selection.
        reset_display_button (QPushButton):
            Reset manual and automatic display adjustments.
    """

    display_changed = pyqtSignal()

    def __init__(self, *, length_unit: LengthUnit = DEFAULT_LENGTH_UNIT) -> None:
        super().__init__()
        self.scale = ScaleSpinBox(length_unit)
        self.pixels = QLabel("0 px")
        self.area = QLabel("Set a scale to calculate area")
        self.area.setWordWrap(True)
        self.selection_tool = SelectionToolbar()
        self.brush_diameter = BrushSizePicker()
        self._brush_size = QWidget()
        brush_layout = QFormLayout(self._brush_size)
        brush_layout.setContentsMargins(0, 0, 0, 0)
        brush_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        brush_layout.addRow("Brush si&ze", self.brush_diameter)
        self.selection_tool.changed.connect(self._update_brush_availability)
        self._update_brush_availability()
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

        self._build_display_adjustments()
        calibration = QGroupBox("Calibration")
        QFormLayout(calibration).addRow("&Scale", self.scale)
        selection = QGroupBox("Selection")
        selection_layout = QVBoxLayout(selection)
        selection_layout.addWidget(self.selection_tool)
        selection_layout.addWidget(self._brush_size)
        selection_layout.addWidget(self.preview)
        selection_layout.addLayout(morphology)
        selection_layout.addLayout(buttons)
        annotations = QGroupBox("Annotations")
        annotation_layout = QHBoxLayout(annotations)
        self.add_dimension = QToolButton()
        self.add_scale_bar = QToolButton()
        self.remove_annotation = QToolButton()
        for button, name in (
            (self.add_dimension, "Add Dimension"),
            (self.add_scale_bar, "Add Scale Bar"),
            (self.remove_annotation, "Remove Annotation"),
        ):
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setIconSize(QSize(TOOL_ICON_SIZE, TOOL_ICON_SIZE))
            button.setAccessibleName(name)
            annotation_layout.addWidget(button)
        annotation_layout.addStretch()

        self.accepted_area = QGroupBox("Accepted area")
        measurement_layout = QVBoxLayout(self.accepted_area)
        measurement_layout.addWidget(self.pixels)
        measurement_layout.addWidget(self.area)
        layout = QVBoxLayout(self)
        for group in (self.display_adjustments, calibration, selection, annotations, self.accepted_area):
            layout.addWidget(group)
        layout.addStretch()

    def set_annotation_actions(self, dimension: QAction, scale_bar: QAction, remove: QAction) -> None:
        """Bind the graphical annotation buttons to the window's shared actions.

        Args:
            dimension (QAction):
                Action that begins placing a dimension.
            scale_bar (QAction):
                Action that configures and places a scale bar.
            remove (QAction):
                Action that enables removal by clicking an annotation.
        """
        for button, action in (
            (self.add_dimension, dimension),
            (self.add_scale_bar, scale_bar),
            (self.remove_annotation, remove),
        ):
            action.setToolTip(button.accessibleName())
            action.setIconVisibleInMenu(False)
            button.setDefaultAction(action)
        self._update_annotation_icons()

    def _update_annotation_icons(self) -> None:
        """Draw annotation symbols in the same style as the selection tools."""
        colour = self.palette().buttonText().color()
        for button in (self.add_dimension, self.add_scale_bar, self.remove_annotation):
            action = button.defaultAction()
            if action is None:
                continue
            pixmap, painter = _tool_icon_canvas(colour)
            if button is self.add_dimension:
                painter.drawLine(3, 6, 3, 16)
                painter.drawLine(19, 6, 19, 16)
                painter.drawLine(4, 11, 18, 11)
                painter.drawPolyline(QPolygonF([QPointF(7, 8), QPointF(4, 11), QPointF(7, 14)]))
                painter.drawPolyline(QPolygonF([QPointF(15, 8), QPointF(18, 11), QPointF(15, 14)]))
            elif button is self.add_scale_bar:
                painter.drawLine(8, 7, 14, 7)
                painter.fillRect(QRectF(3, 12, 16, 4), colour)
            else:
                painter.drawLine(4, 7, 18, 7)
                painter.drawLine(8, 4, 14, 4)
                painter.drawPolyline(QPolygonF([QPointF(6, 7), QPointF(7, 18), QPointF(15, 18), QPointF(16, 7)]))
                painter.drawLine(10, 10, 10, 15)
                painter.drawLine(12, 10, 12, 15)
            painter.end()
            action.setIcon(QIcon(pixmap))

    def changeEvent(self, event: QEvent) -> None:
        """Refresh the annotation icons when the theme palette changes.

        Args:
            event (QEvent):
                Widget change event.
        """
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "remove_annotation"):
            self._update_annotation_icons()

    def _build_display_adjustments(self) -> None:
        """Build the slider and curve tabs with the shared correction controls."""
        self.brightness = self._slider("Brightness")
        self.contrast = self._slider("Contrast")
        self.hue = self._slider("Hue", limit=180, unit="°")
        self.saturation = self._slider("Saturation")
        self.cyan_red = self._slider("Cyan / Red")
        self.magenta_green = self._slider("Magenta / Green")
        self.yellow_blue = self._slider("Yellow / Blue")
        self.display_adjustments = QGroupBox("Display adjustments")
        display_layout = QVBoxLayout(self.display_adjustments)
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
        channel.installEventFilter(self)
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
        curves_layout.addWidget(self.curves, alignment=Qt.AlignmentFlag.AlignTop)
        self.display_tabs.addTab(curves_page, "Curves")

        self.auto_colour_button = QPushButton("Auto-colour correct")
        self.auto_colour_button.setToolTip("Use the trial selection to stretch colours across the whole image.")
        self.reset_display_button = QPushButton("Reset display")
        display_layout.addWidget(self.display_tabs)
        display_layout.addWidget(self.auto_colour_button)
        display_layout.addWidget(self.reset_display_button)

    def set_selection_enabled(self, enabled: bool) -> None:
        """Enable selection tools and update availability of brush sizing.

        Args:
            enabled (bool):
                Whether the current image accepts selection gestures.
        """
        self.selection_tool.setEnabled(enabled)
        self._update_brush_availability()

    def _update_brush_availability(self) -> None:
        """Enable brush sizing when an available brush or eraser is selected."""
        self._brush_size.setEnabled(
            self.selection_tool.isEnabled() and self.selection_tool.current_tool in ("brush", "eraser")
        )

    def _slider(self, name: str, *, limit: int = 100, unit: str = "") -> QSlider:
        """Build a centred slider with a value tooltip and change signal."""
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        slider.installEventFilter(self)
        slider.setRange(-limit, limit)
        slider.setAccessibleName(name)
        slider.valueChanged.connect(lambda value: slider.setToolTip(f"{name} {value:+d}{unit}"))
        slider.valueChanged.connect(self.display_changed)
        slider.setToolTip(f"{name} +0{unit}")
        return slider

    def eventFilter(self, watched, event: QEvent) -> bool:
        """Focus display controls before they receive a wheel adjustment.

        Args:
            watched (QObject):
                Display control receiving the event.
            event (QEvent):
                Event being filtered.

        Returns:
            (bool):
                Whether the base filter handled the event.
        """
        if event.type() == QEvent.Type.Wheel and isinstance(watched, QWidget):
            watched.setFocus(Qt.FocusReason.MouseFocusReason)
        return super().eventFilter(watched, event)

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
