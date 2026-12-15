"""Image conversion and live capture through Qt Multimedia."""

from time import monotonic

import numpy as np
from numpy.typing import NDArray
from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QImage
from PyQt6.QtMultimedia import (
    QCamera,
    QCameraDevice,
    QMediaCaptureSession,
    QMediaDevices,
    QVideoFrame,
    QVideoSink,
)


def image_to_rgb(image: QImage) -> NDArray[np.uint8]:
    """Copy visible RGB pixels out of Qt-owned storage, excluding row padding."""
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    rows = np.frombuffer(bits, dtype=np.uint8).reshape(
        (image.height(), image.bytesPerLine())
    )
    return (
        rows[:, : image.width() * 3].reshape((image.height(), image.width(), 3)).copy()
    )


def rgb_to_image(rgb: NDArray[np.uint8]) -> QImage:
    """Copy an RGB array into a standalone Qt image."""
    rgb = np.ascontiguousarray(rgb)
    height, width, _ = rgb.shape
    return QImage(
        rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888
    ).copy()


class CameraFeed(QObject):
    """Own one active camera and deliver decoded preview frames."""

    devices_changed = pyqtSignal()
    frame_ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._devices = QMediaDevices(self)
        self._devices.videoInputsChanged.connect(self.devices_changed)
        self._session = QMediaCaptureSession(self)
        self._sink = QVideoSink(self)
        self._last_frame = 0.0
        self._camera: QCamera | None = None

    def devices(self) -> list[QCameraDevice]:
        return self._devices.videoInputs()

    def start(self, device: QCameraDevice) -> None:
        self.stop()
        self._camera = QCamera(device, self)
        self._last_frame = 0.0
        self._camera.errorOccurred.connect(self._camera_error)
        self._session.setCamera(self._camera)
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._session.setVideoSink(self._sink)
        self._camera.start()

    def stop(self) -> None:
        camera = self._camera
        if camera is None:
            return
        self._camera = None
        self._sink.videoFrameChanged.disconnect(self._on_frame)
        camera.errorOccurred.disconnect(self._camera_error)
        self._session.setVideoSink(None)
        camera.stop()
        self._session.setCamera(None)
        camera.deleteLater()

    def _camera_error(self, error: QCamera.Error, description: str) -> None:
        if self.sender() is self._camera and error != QCamera.Error.NoError:
            self.failed.emit(description or error.name)

    def _on_frame(self, frame: QVideoFrame) -> None:
        now = monotonic()
        if (
            self._camera is not None
            and frame.isValid()
            and now - self._last_frame >= 0.05
        ):
            image = frame.toImage()
            if not image.isNull():
                self._last_frame = now
                self.frame_ready.emit(image_to_rgb(image))
