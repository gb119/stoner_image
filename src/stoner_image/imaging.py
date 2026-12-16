"""Convert Qt images and capture live frames through Qt Multimedia.

The conversion functions copy pixels between Qt and NumPy. The camera interface
owns multimedia resources and emits independent RGB frame arrays.
"""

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
    """Copy visible RGB pixels out of Qt-owned storage.

    Args:
        image (QImage):
            Image to convert to 8-bit RGB.

    Returns:
        (NDArray[np.uint8]):
            An independent array of shape ``(height, width, 3)`` excluding row padding.
    """
    image = image.convertToFormat(QImage.Format.Format_RGB888)
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    rows = np.frombuffer(bits, dtype=np.uint8).reshape((image.height(), image.bytesPerLine()))
    return rows[:, : image.width() * 3].reshape((image.height(), image.width(), 3)).copy()


def rgb_to_image(rgb: NDArray[np.uint8], *, alpha: NDArray[np.uint8] | None = None) -> QImage:
    """Copy an RGB array into a standalone Qt image.

    Args:
        rgb (NDArray[np.uint8]):
            Source pixels of shape ``(height, width, 3)`` in RGB order.

    Keyword Parameters:
        alpha (NDArray[np.uint8] | None):
            Optional opacity plane with the same height and width as the image.

    Returns:
        (QImage):
            An RGB or straight-alpha RGBA image with its own pixel storage.
    """
    height, width, _ = rgb.shape
    if alpha is None:
        pixels = np.ascontiguousarray(rgb)
        image_format = QImage.Format.Format_RGB888
    else:
        pixels = np.empty((height, width, 4), dtype=np.uint8)
        pixels[..., :3] = rgb
        pixels[..., 3] = alpha
        image_format = QImage.Format.Format_RGBA8888
    return QImage(pixels.data, width, height, pixels.strides[0], image_format).copy()


class CameraFeed(QObject):
    """Own one active camera and deliver decoded preview frames.

    Args:
        parent (QObject | None):
            Optional Qt owner for the feed and its multimedia resources.

    Attributes:
        devices_changed (pyqtSignal):
            Emitted when the available video input devices change.
        frame_ready (pyqtSignal):
            Emits an 8-bit RGB array for a decoded preview frame.
        failed (pyqtSignal):
            Emits an error description from the active camera.
    """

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
        self._paused = False

    def devices(self) -> list[QCameraDevice]:
        """List the video inputs currently available to Qt.

        Returns:
            (list[QCameraDevice]):
                Available camera descriptors.
        """
        return self._devices.videoInputs()

    def start(self, device: QCameraDevice) -> None:
        """Replace the active camera and start delivering frames.

        Args:
            device (QCameraDevice):
                Video input to initialise and start.
        """
        self.stop()
        self._camera = QCamera(device, self)
        self._last_frame = 0.0
        self._camera.errorOccurred.connect(self._camera_error)
        self._session.setCamera(self._camera)
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._session.setVideoSink(self._sink)
        self._camera.start()

    def set_paused(self, paused: bool) -> None:
        """Suspend or resume capture on the configured camera.

        Args:
            paused (bool):
                Pause frame capture when true and resume when false.
        """
        if self._camera is not None and paused != self._paused:
            self._paused = paused
            self._last_frame = 0.0
            self._camera.setActive(not paused)

    def stop(self) -> None:
        """Stop the active camera and release its capture connections."""
        camera = self._camera
        if camera is None:
            return
        self._camera = None
        self._paused = False
        self._sink.videoFrameChanged.disconnect(self._on_frame)
        camera.errorOccurred.disconnect(self._camera_error)
        self._session.setVideoSink(None)
        camera.stop()
        self._session.setCamera(None)
        camera.deleteLater()

    def _camera_error(self, error: QCamera.Error, description: str) -> None:
        """Forward errors from the currently active camera."""
        if self.sender() is self._camera and error != QCamera.Error.NoError:
            self.failed.emit(description or error.name)

    def _on_frame(self, frame: QVideoFrame) -> None:
        """Decode and emit the latest valid frame at the preview rate."""
        now = monotonic()
        if self._camera is not None and not self._paused and frame.isValid() and now - self._last_frame >= 0.05:
            image = frame.toImage()
            if not image.isNull():
                self._last_frame = now
                self.frame_ready.emit(image_to_rgb(image))
