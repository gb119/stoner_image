"""Edit the bounded transfer curves used by the display adjustments."""

from bisect import bisect_left

import numpy as np
from numpy.typing import NDArray

import pyqtgraph as pg
from PyQt6.QtCore import QLineF, QPointF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QSizePolicy

from .adjustments import curve_values

LEVELS = np.linspace(0, 1, 256)
IDENTITY = ((0.0, 0.0), (1.0, 1.0))
MIN_SPACING = 1 / 255


class CurvePlot(pg.GraphicsLayoutWidget):
    """Edit a shared value curve and three individual RGB curves.

    Attributes:
        changed (pyqtSignal):
            Emitted when a curve edit changes the transfer table.
        table (NDArray[np.uint8] | None):
            The combined 256-by-3 lookup table, or ``None`` for identity.
    """

    changed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self.setAccessibleName("Transfer curve")
        self.setToolTip("Click to add a control point, drag to adjust it, or right-click to remove it.")
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._points = [list(IDENTITY) for _ in range(4)]
        self._channel = 0
        self._drag_index: int | None = None
        self.table: NDArray[np.uint8] | None = None
        self._plot = self.addPlot(enableMenu=False)
        self._view = self._plot.getViewBox()
        self._plot.hideButtons()
        self._view.setMouseEnabled(x=False, y=False)
        self._plot.showGrid(x=True, y=True, alpha=0.23)
        self._plot.setLabel("bottom", "Input")
        self._plot.setLabel("left", "Output")
        self._view.setLimits(xMin=0, xMax=1, yMin=0, yMax=1)
        self._view.setRange(xRange=(0, 1), yRange=(0, 1), padding=0)
        self._diagonal = self._plot.plot([0, 1], [0, 1])
        self._curve = self._plot.plot()
        self._handles = pg.ScatterPlotItem(size=8)
        self._plot.addItem(self._handles)
        self.set_dark_mode(False)
        self._redraw()

    def sizeHint(self) -> QSize:
        """Suggest a square layout when the available width is unknown.

        Returns:
            (QSize):
                The preferred initial width and height.
        """
        return QSize(260, 260)

    def heightForWidth(self, width: int) -> int:
        """Request the same height as the width available in the tab.

        Args:
            width (int):
                Width allocated to the curve editor in logical pixels.

        Returns:
            (int):
                The preferred height of the editor in logical pixels.
        """
        return width

    def set_channel(self, channel: int) -> None:
        """Show the chosen curve in the editor.

        Args:
            channel (int):
                Zero for the shared value curve, or one to three for RGB.
        """
        self._channel = channel
        self._drag_index = None
        self._redraw()

    def reset_curve(self) -> None:
        """Restore the active curve to the diagonal."""
        self._reset_curves((self._channel,))

    def reset_all(self) -> bool:
        """Restore the shared and individual curves to the diagonal.

        Returns:
            (bool):
                Whether any control points changed.
        """
        return self._reset_curves(range(len(self._points)))

    def _reset_curves(self, channels) -> bool:
        """Reset the chosen curves and notify the image when they change."""
        changed = False
        self._drag_index = None
        for channel in channels:
            if tuple(self._points[channel]) != IDENTITY:
                self._points[channel] = list(IDENTITY)
                changed = True
        if changed:
            self._update_table()
        return changed

    def set_dark_mode(self, dark: bool) -> None:
        """Adapt the plot and controls to the active application theme.

        Args:
            dark (bool):
                Whether the application uses its dark palette.
        """
        self.setBackground("#141820" if dark else "#f8fafd")
        axis_colour = "#aebbd0" if dark else "#515f75"
        for name in ("left", "bottom"):
            axis = self._plot.getAxis(name)
            axis.setPen(axis_colour)
            axis.setTextPen(axis_colour)
        self._diagonal.setPen(pg.mkPen(axis_colour, style=Qt.PenStyle.DashLine))
        curve_colour = "#65dcff" if dark else "#006788"
        self._curve.setPen(pg.mkPen(curve_colour, width=2))
        self._handles.setBrush(curve_colour)
        self._handles.setPen(axis_colour)

    def _redraw(self) -> None:
        """Plot the active curve and its editable points."""
        points = self._points[self._channel]
        self._curve.setData(LEVELS, curve_values(points, LEVELS))
        x, y = zip(*points, strict=True)
        self._handles.setData(x, y)

    def _update_table(self) -> None:
        """Compose the shared curve with each of the RGB curves."""
        tables = [np.rint(255 * curve_values(points, LEVELS)).astype(np.uint8) for points in self._points]
        shared, *channels = tables
        table = np.column_stack([channel[shared] for channel in channels])
        self.table = None if np.all(table == np.arange(256)[:, None]) else table
        self._redraw()
        self.changed.emit()

    def _point_index(self, position: QPointF) -> int | None:
        """Find the nearest curve handle within eight viewport pixels."""
        to_viewport = self.viewportTransform()
        points = self._points[self._channel]
        distances = [
            QLineF(position, to_viewport.map(self._view.mapViewToScene(QPointF(x, y)))).length() for x, y in points
        ]
        nearest = int(np.argmin(distances))
        return nearest if distances[nearest] <= 8 else None

    def _curve_position(self, event: QMouseEvent) -> QPointF:
        """Map the mouse position to the normalised input and output axes."""
        return self._view.mapSceneToView(self.mapToScene(event.position().toPoint()))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Add, pick up or remove a control point.

        Args:
            event (QMouseEvent):
                Mouse press in the plot viewport.
        """
        position = self.mapToScene(event.position().toPoint())
        if not self._view.sceneBoundingRect().contains(position):
            super().mousePressEvent(event)
            return

        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            self.setFocus(Qt.FocusReason.MouseFocusReason)
        points = self._points[self._channel]
        index = self._point_index(event.position())
        if event.button() == Qt.MouseButton.RightButton:
            if index is not None and 0 < index < len(points) - 1:
                del points[index]
                self._drag_index = None
                self._update_table()
        elif event.button() == Qt.MouseButton.LeftButton:
            self._drag_index = index
            if index is None:
                point = self._curve_position(event)
                index = bisect_left([x for x, _ in points], point.x())
                if 0 < index < len(points):
                    lower = points[index - 1][0] + MIN_SPACING
                    upper = points[index][0] - MIN_SPACING
                    if lower <= upper:
                        points.insert(index, (max(lower, min(point.x(), upper)), min(1, max(0, point.y()))))
                        self._drag_index = index
                        self._update_table()
        event.accept()

    def _drag_point(self, event: QMouseEvent) -> None:
        """Move a picked-up handle within the domain and its neighbours."""
        index = self._drag_index
        if index is None:
            return
        point = self._curve_position(event)
        points = self._points[self._channel]
        x = points[index][0]
        if 0 < index < len(points) - 1:
            lower = points[index - 1][0] + MIN_SPACING
            upper = points[index + 1][0] - MIN_SPACING
            x = max(lower, min(point.x(), upper))
        new_point = (x, min(1, max(0, point.y())))
        if new_point != points[index]:
            points[index] = new_point
            self._update_table()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Move the current handle while it is held.

        Args:
            event (QMouseEvent):
                Pointer motion in the plot viewport.
        """
        if self._drag_index is None:
            super().mouseMoveEvent(event)
            return
        self._drag_point(event)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Place the dragged control point.

        Args:
            event (QMouseEvent):
                Mouse release in the plot viewport.
        """
        if self._drag_index is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag_point(event)
            self._drag_index = None
            event.accept()
            return
        super().mouseReleaseEvent(event)
