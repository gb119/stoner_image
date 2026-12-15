"""PyQtGraph image, overlays, and interactive colour histograms."""

import math
from types import SimpleNamespace
from typing import Literal

import numpy as np
import pyqtgraph as pg
from numpy.typing import NDArray
from PyQt6.QtCore import QEvent, QLineF, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent, QPainterPath, QPolygonF
from PyQt6.QtWidgets import (
    QGraphicsLineItem,
    QGraphicsPathItem,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .measurement import (
    ROI,
    Bounds,
    HistogramCounts,
    ImagePoint,
    Measurement,
    Pixel,
    Polygon,
    ROIShape,
)

type SelectionTool = ROIShape | Literal["polygon"]


class ImageView(pg.GraphicsLayoutWidget):
    """Display RGB data and emit point or ROI selections in image coordinates."""

    pixel_clicked = pyqtSignal(int, int)
    roi_selected = pyqtSignal(object)
    polygon_selected = pyqtSignal(object)
    polygon_drawing_changed = pyqtSignal()
    calibration_anchor_set = pyqtSignal()
    calibration_line_measured = pyqtSignal(float)

    def __init__(self) -> None:
        super().__init__()
        self._view = self.addViewBox(lockAspect=True, invertY=True, enableMenu=False)
        self._image = pg.ImageItem(axisOrder="row-major")
        self._overlay = pg.ImageItem(axisOrder="row-major")
        self._roi_outline = QGraphicsPathItem()
        self._roi_outline.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._roi_outline.setPen(
            pg.mkPen("#65dcff", width=2, style=Qt.PenStyle.DashLine, cosmetic=True)
        )
        self._tool: SelectionTool | None = None
        self._roi_start: Pixel | None = None
        self._draft_roi: ROI | Polygon | None = None
        self._polygon_vertices: list[ImagePoint] = []
        self._polygon_start_marker = pg.ScatterPlotItem(size=8, brush="#65dcff")
        self._calibrating = False
        self._calibration_start: QPointF | None = None
        self._calibration_line = QGraphicsLineItem()
        self._calibration_line.setPen(pg.mkPen("#ff71d4", width=2, cosmetic=True))
        self._calibration_line.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._calibration_line.hide()
        self._seed = pg.ScatterPlotItem(
            symbol="+", size=17, pen=pg.mkPen("white", width=2), brush=None
        )
        self._view.addItem(self._image)
        self._view.addItem(self._overlay)
        self._view.addItem(self._roi_outline, ignoreBounds=True)
        self._view.addItem(self._polygon_start_marker, ignoreBounds=True)
        self._view.addItem(self._seed, ignoreBounds=True)
        self._view.addItem(self._calibration_line, ignoreBounds=True)
        self.scene().sigMouseClicked.connect(self._on_click)

    def set_dark_mode(self, dark: bool) -> None:
        self.setBackground("#141820" if dark else "#e5eaf1")

    def show_rgb(self, rgb: NDArray[np.uint8], *, fit: bool = False) -> None:
        self._image.setImage(rgb, autoLevels=False, levels=None)
        if fit:
            self.fit_image()

    def fit_image(self) -> None:
        if self._image.image is not None:
            self._view.setRange(rect=self._image.boundingRect(), padding=0.025)

    def clear_image(self) -> None:
        self._roi_start = None
        self.cancel_polygon()
        self.end_calibration()
        self._image.clear()
        self.show_regions(None)

    def displayed_pixels(
        self, *, with_selection: bool = False
    ) -> NDArray[np.uint8] | None:
        """Return the displayed RGB raster, optionally composited with the selection."""
        rgb = self._image.image
        overlay = self._overlay.image
        if rgb is None or overlay is None or not with_selection:
            return rgb
        alpha = overlay[..., 3:4].astype(np.uint16)
        blended = (rgb * (255 - alpha) + overlay[..., :3] * alpha + 127) // 255
        return blended.astype(np.uint8)

    def show_regions(self, measurement: Measurement | None) -> None:
        self._seed.clear()
        draft = measurement.draft if measurement is not None else None
        self._draft_roi = (draft.polygon or draft.roi) if draft is not None else None
        if self._roi_start is None and not self.drawing_polygon:
            self._draw_roi(self._draft_roi)
        if measurement is None or not (measurement.regions or measurement.draft):
            self._overlay.clear()
            return

        editing_id = draft.region_id if draft is not None else 0
        colours = np.zeros((max(measurement.regions, default=0) + 1, 4), dtype=np.uint8)
        for region_id, region in measurement.regions.items():
            if region_id != editing_id:
                colours[region_id] = (
                    (180, 128, 245, 145) if region.excluded else (33, 219, 169, 115)
                )
        overlay = colours[measurement.owners]
        if draft is not None:
            overlay[draft.mask] = (255, 184, 60, 155)
            if draft.seed is not None:
                x, y = draft.seed
                self._seed.setData([x + 0.5], [y + 0.5])
        self._overlay.setImage(overlay, autoLevels=False, levels=None)

    def set_selection_tool(self, tool: SelectionTool | None) -> None:
        """Choose a selection tool, with None selecting the point tool."""
        if tool == self._tool:
            return
        self._tool = tool
        self._roi_start = None
        self.cancel_polygon()
        self._draw_roi(self._draft_roi)
        self._update_tool_cursor()

    @property
    def calibrating(self) -> bool:
        return self._calibrating

    def begin_calibration(self) -> None:
        """Arm the two-click line tool while preserving the selection preview."""
        self._calibrating = True
        self._calibration_start = None
        self._calibration_line.hide()
        self._roi_start = None
        self.cancel_polygon()
        self._draw_roi(self._draft_roi)
        self._update_tool_cursor()

    def end_calibration(self) -> None:
        self._calibrating = False
        self._calibration_start = None
        self._calibration_line.hide()
        self._update_tool_cursor()

    def _update_tool_cursor(self) -> None:
        if self._calibrating or self._tool is not None:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.viewport().unsetCursor()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            not self._calibrating
            and self._tool in ("rectangle", "ellipse")
            and event.button() == Qt.MouseButton.LeftButton
        ):
            scene_pos = self.mapToScene(event.position().toPoint())
            if self._view.sceneBoundingRect().contains(scene_pos):
                self._roi_start = self._pixel_at(scene_pos)
                if self._roi_start is not None:
                    self.setFocus(Qt.FocusReason.MouseFocusReason)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._calibration_start is not None:
            scene_pos = self.mapToScene(event.position().toPoint())
            point = self._image.mapFromScene(scene_pos)
            if self._image.boundingRect().contains(point):
                self._calibration_line.setLine(QLineF(self._calibration_start, point))
        if self._roi_start is not None:
            self._draw_roi(self._roi_at(event))
            event.accept()
            return
        if self.drawing_polygon:
            scene_pos = self.mapToScene(event.position().toPoint())
            self._draw_polygon_preview(scene_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._roi_start is not None and event.button() == Qt.MouseButton.LeftButton:
            roi = self._roi_at(event)
            self._roi_start = None
            self._draw_roi(self._draft_roi)
            if roi is not None:
                self.roi_selected.emit(roi)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _roi_at(self, event: QMouseEvent) -> ROI | None:
        scene_pos = self.mapToScene(event.position().toPoint())
        last = self._pixel_at(scene_pos, clamp=True)
        first, shape = self._roi_start, self._tool
        if (
            first is None
            or last is None
            or first == last
            or shape not in ("rectangle", "ellipse")
        ):
            return None
        return ROI.between(shape, first, last)

    def _draw_roi(self, roi: ROI | Polygon | None) -> None:
        path = QPainterPath()
        if isinstance(roi, Polygon):
            path.addPolygon(QPolygonF([QPointF(*vertex) for vertex in roi.vertices]))
            path.closeSubpath()
        elif roi is not None:
            rect = QRectF(roi.left, roi.top, roi.right - roi.left, roi.bottom - roi.top)
            if roi.shape == "ellipse":
                path.addEllipse(rect)
            else:
                path.addRect(rect)
        self._roi_outline.setPath(path)

    def _pixel_at(self, scene_pos: QPointF, *, clamp: bool = False) -> Pixel | None:
        if self._image.image is None:
            return None
        point = self._image.mapFromScene(scene_pos)
        x, y = math.floor(point.x()), math.floor(point.y())
        height, width = self._image.image.shape[:2]
        if clamp:
            return min(max(x, 0), width - 1), min(max(y, 0), height - 1)
        if 0 <= x < width and 0 <= y < height:
            return x, y
        return None

    def _on_click(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        scene_pos = event.scenePos()
        if not self._view.sceneBoundingRect().contains(scene_pos):
            return
        pixel = self._pixel_at(scene_pos)
        if pixel is None:
            return
        if self._calibrating:
            self._click_calibration_point(self._image.mapFromScene(scene_pos))
        elif self._tool == "polygon":
            self._click_polygon(scene_pos)
        elif self._tool is None:
            self.pixel_clicked.emit(*pixel)

    @property
    def drawing_polygon(self) -> bool:
        return bool(self._polygon_vertices)

    @property
    def can_close_polygon(self) -> bool:
        return len(self._polygon_vertices) >= 3

    def _near_polygon_start(self, scene_pos: QPointF) -> bool:
        if not self.can_close_polygon:
            return False
        start = self._image.mapToScene(QPointF(*self._polygon_vertices[0]))
        transform = self.viewportTransform()
        return QLineF(transform.map(start), transform.map(scene_pos)).length() <= 8

    def _click_polygon(self, scene_pos: QPointF) -> None:
        if self._near_polygon_start(scene_pos):
            self.close_polygon()
            return
        point = self._image.mapFromScene(scene_pos)
        vertex = (point.x(), point.y())
        if self.drawing_polygon and self._polygon_vertices[-1] == vertex:
            return
        if not self.drawing_polygon:
            self._polygon_start_marker.setData([vertex[0]], [vertex[1]])
        self._polygon_vertices.append(vertex)
        self._draw_polygon_preview()
        self.polygon_drawing_changed.emit()

    def _draw_polygon_preview(self, cursor: QPointF | None = None) -> None:
        points = QPolygonF([QPointF(*vertex) for vertex in self._polygon_vertices])
        if cursor is not None and self._pixel_at(cursor) is not None:
            end = (
                points[0]
                if self._near_polygon_start(cursor)
                else self._image.mapFromScene(cursor)
            )
            points.append(end)
        path = QPainterPath()
        path.addPolygon(points)
        self._roi_outline.setPath(path)

    def close_polygon(self) -> None:
        if self.can_close_polygon:
            polygon = Polygon(tuple(self._polygon_vertices))
            self.cancel_polygon()
            self.polygon_selected.emit(polygon)

    def cancel_polygon(self) -> None:
        if self.drawing_polygon:
            self._polygon_vertices.clear()
            self._polygon_start_marker.clear()
            self._draw_roi(self._draft_roi)
            self.polygon_drawing_changed.emit()

    def _click_calibration_point(self, point: QPointF) -> None:
        if self._calibration_start is None:
            self._calibration_start = point
            self._calibration_line.setLine(QLineF(point, point))
            self._calibration_line.show()
            self.calibration_anchor_set.emit()
            return
        line = QLineF(self._calibration_start, point)
        if not line.isNull():
            self._calibration_line.setLine(line)
            self._calibration_start = None
            self._calibrating = False
            self.calibration_line_measured.emit(line.length())


class ChannelHistograms(QWidget):
    """Show one aligned intensity histogram and editable range per channel."""

    ranges_changed = pyqtSignal()
    CHANNELS = ("R", "G", "B", "Grey")

    def __init__(self) -> None:
        super().__init__()
        self._plots = pg.GraphicsLayoutWidget()
        self._plots.viewport().installEventFilter(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._caption = QLabel("Colour histograms")
        layout.addWidget(self._caption)
        layout.addWidget(self._plots)
        self._curves: list[pg.PlotDataItem] = []
        self._channels: list[pg.PlotItem] = []
        self._ranges: list[pg.LinearRegionItem] = []
        self._markers: list[pg.InfiniteLine] = []
        self._image_counts: HistogramCounts | None = None
        self._setting_ranges = False
        for row in range(len(self.CHANNELS)):
            self._add_channel(row)
        self.set_dark_mode(False)
        self.clear_selection()

    def _add_channel(self, row: int) -> None:
        plot = self._plots.addPlot(row=row, col=0, enableMenu=False)
        plot.setMouseEnabled(x=False, y=False)
        plot.hideButtons()
        plot.setXRange(0, 255, padding=0.01)
        plot.getAxis("left").setWidth(51)
        plot.getAxis("left").setStyle(showValues=False)
        plot.showAxis("bottom", row == 3)
        self._channels.append(plot)
        self._curves.append(plot.plot())
        region = pg.LinearRegionItem((0, 255), bounds=(0, 255), swapMode="sort")
        marker = pg.InfiniteLine()
        region.sigRegionChanged.connect(self._emit_change)
        plot.addItem(region, ignoreBounds=True)
        plot.addItem(marker, ignoreBounds=True)
        self._ranges.append(region)
        self._markers.append(marker)

    def set_dark_mode(self, dark: bool) -> None:
        """Update channel and range colours for the plot background."""
        self._plots.setBackground("#141820" if dark else "#f8fafd")
        colours = (
            ("#ff8189", "#69dea9", "#81b5ff", "#cad5e6")
            if dark
            else ("#a52843", "#176a4b", "#245eb0", "#435875")
        )
        axis_colour = "#aebbd0" if dark else "#515f75"
        for label, colour, plot, curve, region, marker in zip(
            self.CHANNELS,
            colours,
            self._channels,
            self._curves,
            self._ranges,
            self._markers,
            strict=True,
        ):
            plot.setLabel("left", label, color=colour)
            for side in ("left", "bottom"):
                axis = plot.getAxis(side)
                axis.setPen(axis_colour)
                axis.setTextPen(axis_colour)
            curve.setPen(pg.mkPen(colour, width=1.4))
            shade = pg.mkColor(colour)
            shade.setAlpha(48)
            region.setBrush(shade)
            hover = pg.mkColor(colour)
            hover.setAlpha(75)
            region.setHoverBrush(hover)
            for line in region.lines:
                line.setPen(colour)
            marker.setPen("white" if dark else "#132032", width=1)

    def set_counts(self, counts: HistogramCounts) -> None:
        self._image_counts = counts
        self.show_sample(None)

    def clear_counts(self) -> None:
        self._image_counts = None
        self.show_sample(None)

    def show_sample(self, counts: HistogramCounts | None) -> None:
        """Display the ROI sample for a draft, or return to the full image."""
        if counts is None:
            self._caption.setText("Colour histograms")
            counts = self._image_counts
        else:
            self._caption.setText(
                f"Colour histograms · ROI sample ({counts[0].sum():,} px)"
            )
        if counts is not None:
            for curve, values in zip(self._curves, counts, strict=True):
                curve.setData(values)
        else:
            for curve in self._curves:
                curve.clear()

    def show_selection(self, bounds: Bounds, values: tuple[int, ...]) -> None:
        self._setting_ranges = True
        for region, marker, limits, value in zip(
            self._ranges, self._markers, bounds, values, strict=True
        ):
            region.setRegion(limits)
            marker.setValue(value)
            region.show()
            marker.show()
        self._setting_ranges = False

    def clear_selection(self) -> None:
        for item in (*self._ranges, *self._markers):
            item.hide()
        self._plots.viewport().unsetCursor()

    def _update_hover_cursor(self, event: QMouseEvent) -> None:
        """Use PyQtGraph's drag hit order even when it throttles hover events."""
        scene_pos = self._plots.mapToScene(event.position().toPoint())
        hit = SimpleNamespace(scenePos=lambda: scene_pos)
        items = self._plots.scene().itemsNearEvent(hit, hoverable=True)
        viewport = self._plots.viewport()
        for item in items:
            if (
                isinstance(item, (pg.InfiniteLine, pg.LinearRegionItem))
                and item.movable
            ):
                cursor = (
                    Qt.CursorShape.SizeHorCursor
                    if isinstance(item, pg.InfiniteLine)
                    else Qt.CursorShape.OpenHandCursor
                )
                viewport.setCursor(cursor)
                return
        viewport.unsetCursor()

    def eventFilter(self, watched, event: QEvent) -> bool:
        if watched is self._plots.viewport():
            if event.type() == QEvent.Type.Leave:
                watched.unsetCursor()
            elif (
                event.type() in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)
                and not event.buttons() & Qt.MouseButton.LeftButton
            ):
                self._update_hover_cursor(event)
        return super().eventFilter(watched, event)

    def bounds(self) -> Bounds:
        return tuple(tuple(map(round, item.getRegion())) for item in self._ranges)

    def _emit_change(self) -> None:
        if not self._setting_ranges:
            self.ranges_changed.emit()

    def closeEvent(self, event) -> None:
        self._plots.close()
        super().closeEvent(event)
