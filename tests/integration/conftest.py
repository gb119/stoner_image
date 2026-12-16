"""Provide managed Qt windows and camera doubles for integration workflows."""

import gc
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PyQt6.QtCore import QCoreApplication, QEvent, QObject, QSettings, pyqtSignal
from PyQt6.QtWidgets import QApplication, QWidget
from pytestqt.qtbot import QtBot

from stoner_image.app import MainWindow


class FakeDevice:
    """Describe the single default microscope camera used in the tests."""

    def description(self) -> str:
        """Return the camera label shown in the source selector.

        Returns:
            (str):
                The test camera's display name.
        """
        return "Microscope camera"

    def id(self) -> bytes:
        """Return the stable identifier of the test camera.

        Returns:
            (bytes):
                The identifier used to retain the selected device.
        """
        return b"microscope"

    def isDefault(self) -> bool:  # noqa: N802
        """Report whether this device is the default video input.

        Returns:
            (bool):
                True for the single available test device.
        """
        return True


class FakeCamera(QObject):
    """Provide the camera contract without opening any hardware.

    Attributes:
        devices_changed (pyqtSignal):
            Signal for simulated changes to available devices.
        frame_ready (pyqtSignal):
            Signal for supplying synthetic RGB frames.
        failed (pyqtSignal):
            Signal for simulating a capture error.
        running (bool):
            Whether the fake feed has been started and is still active.
    """

    devices_changed = pyqtSignal()
    frame_ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self.running = False

    def devices(self) -> list[FakeDevice]:
        """List the available fake inputs.

        Returns:
            (list[FakeDevice]):
                A list containing one default camera.
        """
        return [FakeDevice()]

    def start(self, _device: FakeDevice) -> None:
        """Record a request to start capture.

        Args:
            _device (FakeDevice):
                Device selected by the application.
        """
        self.running = True

    def stop(self) -> None:
        """Record that capture has stopped."""
        self.running = False

    def set_paused(self, paused: bool) -> None:
        """Record whether active capture is paused.

        Args:
            paused (bool):
                Whether the test feed should stop delivering frames.
        """
        self.running = not paused


@pytest.fixture
def camera_factory() -> type[FakeCamera]:
    """Provide the fake camera constructor to application tests.

    Returns:
        (type[FakeCamera]):
            Constructor for independent simulated camera feeds.
    """
    return FakeCamera


@pytest.fixture
def managed_qt_widget(qtbot: QtBot, qapp: QApplication) -> Iterator[Callable[[QWidget], QWidget]]:
    """Retain widgets until pytest-qt closes them and Qt processes deletion.

    Args:
        qtbot (QtBot):
            Fixture that closes and schedules deletion of registered widgets.
        qapp (QApplication):
            Qt application that owns the event queue.

    Yields:
        (Callable[[QWidget], QWidget]):
            A function that registers a widget and returns it.
    """
    widgets: list[QWidget] = []

    def manage(widget: QWidget) -> QWidget:
        """Retain a widget and register it for pytest-qt teardown."""
        widgets.append(widget)
        qtbot.addWidget(widget)
        return widget

    yield manage

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()
    widgets.clear()
    gc.collect()


@pytest.fixture
def window(managed_qt_widget: Callable[[MainWindow], MainWindow], tmp_path: Path) -> MainWindow:
    """Open a test window with a simulated camera and isolated preferences.

    Args:
        managed_qt_widget (Callable[[MainWindow], MainWindow]):
            Fixture for registering the window for teardown.
        tmp_path (Path):
            Temporary directory for the settings store.

    Returns:
        (MainWindow):
            A visible application window with its own settings.
    """
    settings = QSettings(str(tmp_path / "appearance.ini"), QSettings.Format.IniFormat)
    widget = managed_qt_widget(MainWindow(FakeCamera(), settings))
    widget.show()
    return widget
