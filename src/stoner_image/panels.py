"""Source browser and measurement controls."""

from pathlib import Path

from PyQt6.QtCore import QDir, QStandardPaths, Qt, pyqtSignal
from PyQt6.QtGui import QFileSystemModel, QImageReader
from PyQt6.QtMultimedia import QCameraDevice
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QToolButton,
    QTreeView,
    QVBoxLayout,
    QWidget,
)


def _image_patterns() -> list[str]:
    return sorted(
        f"*.{bytes(fmt).decode('ascii')}"
        for fmt in QImageReader.supportedImageFormats()
    )


class SourcePanel(QWidget):
    """Choose a microscope camera or browse a folder for saved images."""

    image_chosen = pyqtSignal(str)
    live_requested = pyqtSignal()
    capture_requested = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.camera = QComboBox()
        self.camera.setAccessibleName("Camera")
        self.camera.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.camera.setMinimumContentsLength(12)
        self.live = QPushButton("Start live feed")
        self.capture = QPushButton("Capture frame")
        self.live.clicked.connect(self.live_requested)
        self.capture.clicked.connect(self.capture_requested)
        self.capture.setEnabled(False)

        self.file_model = QFileSystemModel(self)
        self.file_model.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot
        )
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
        pictures = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.PicturesLocation
        )
        self.root_path = (
            Path(pictures) if pictures and Path(pictures).is_dir() else Path.home()
        )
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
        old = self.camera.currentData()
        self.camera.clear()
        selected_id = old.id() if old is not None else None
        for device in devices:
            self.camera.addItem(device.description(), device)
            preferred = (
                device.isDefault()
                if selected_id is None
                else selected_id == device.id()
            )
            if preferred:
                self.camera.setCurrentIndex(self.camera.count() - 1)
        if not devices:
            self.camera.addItem("No camera detected")
        self.live.setEnabled(bool(devices))
        self.camera.setEnabled(bool(devices))

    def set_root(self, path: Path) -> None:
        self.root_path = path
        self.folder.setText(path.name or str(path))
        self.folder.setToolTip(str(path))
        self.tree.setRootIndex(self.file_model.setRootPath(str(path)))

    def open_dialog(self) -> str:
        filter_text = "Images (" + " ".join(_image_patterns()) + ");;All files (*)"
        path, _ = QFileDialog.getOpenFileName(
            self, "Open microscope image", str(self.root_path), filter_text
        )
        return path

    def _browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Choose image folder", str(self.root_path)
        )
        if folder:
            self.set_root(Path(folder))

    def _select_file(self, index) -> None:
        if index.isValid() and not self.file_model.isDir(index):
            self.image_chosen.emit(self.file_model.filePath(index))


class ControlsPanel(QWidget):
    """Control the display and show the accepted measurements."""

    def __init__(self) -> None:
        super().__init__()
        self.brightness = self._slider("Brightness")
        self.contrast = self._slider("Contrast")
        self.scale = QDoubleSpinBox()
        self.scale.setAccessibleName("Scale in pixels per micrometre")
        self.scale.setDecimals(6)
        self.scale.setRange(0, 1_000_000)
        self.scale.setSingleStep(0.1)
        self.scale.setSpecialValueText("Uncalibrated")
        self.scale.setKeyboardTracking(False)
        self.scale.setSuffix(" px/µm")
        self.pixels = QLabel("0 px")
        self.area = QLabel("Set a scale to calculate area")
        self.area.setWordWrap(True)
        self.preview = QLabel("Select a film pixel to begin.")
        self.preview.setWordWrap(True)
        self.accept = QToolButton()
        self.remove = QToolButton()
        self.cancel = QToolButton()
        buttons = QHBoxLayout()
        for button in (self.accept, self.remove, self.cancel):
            buttons.addWidget(button)
        buttons.addStretch()

        display = QGroupBox("Display adjustments")
        display_layout = QFormLayout(display)
        display_layout.addRow("&Brightness", self.brightness)
        display_layout.addRow("&Contrast", self.contrast)
        reset = QPushButton("Reset display")
        reset.clicked.connect(self._reset_display)
        display_layout.addRow(reset)
        calibration = QGroupBox("Calibration")
        QFormLayout(calibration).addRow("&Scale", self.scale)
        selection = QGroupBox("Selection")
        selection_layout = QVBoxLayout(selection)
        selection_layout.addWidget(self.preview)
        selection_layout.addLayout(buttons)
        measurement = QGroupBox("Accepted area")
        measurement_layout = QVBoxLayout(measurement)
        measurement_layout.addWidget(self.pixels)
        measurement_layout.addWidget(self.area)
        layout = QVBoxLayout(self)
        for group in (display, calibration, selection, measurement):
            layout.addWidget(group)
        layout.addStretch()

    @staticmethod
    def _slider(name: str) -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-100, 100)
        slider.setAccessibleName(name)
        slider.setValue(0)
        slider.valueChanged.connect(
            lambda value: slider.setToolTip(f"{name} {value:+d}")
        )
        slider.setToolTip(f"{name} +0")
        return slider

    def _reset_display(self) -> None:
        self.brightness.setValue(0)
        self.contrast.setValue(0)
