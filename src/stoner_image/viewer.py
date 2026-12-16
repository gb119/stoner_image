"""Display images and interactive colour histograms with PyQtGraph.

The image view handles selection and calibration gestures. The histogram view
plots logarithmic counts alongside linear intensity range controls.
"""

import math
from types import SimpleNamespace
from typing import Literal

import numpy as np
from numpy.typing import NDArray

import pyqtgraph as pg
from PyQt6.QtCore import QEvent, QLineF, QPointF, QRectF, QSignalBlocker, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainterPath, QPolygonF
from PyQt6.QtWidgets import (
    QButtonGroup,
    QGraphicsEllipseItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QWidget,
)

from .annotations import AnnotationLayer, Dimension, ScaleBar
from .appearance import DEFAULT_IMAGE_COLOURS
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

type SelectionTool = ROIShape | Literal["polygon", "flood", "brush", "eraser"]


class ImageView(pg.GraphicsLayoutWidget):
    """Display RGB data and emit selection gestures in image coordinates.

    The view starts with an empty image, a locked aspect ratio and the point tool.

    Attributes:
        pixel_clicked (pyqtSignal):
            Emits the column and row of a clicked pixel.
        roi_selected (pyqtSignal):
            Emits a rectangle or ellipse drawn on the image.
        polygon_selected (pyqtSignal):
            Emits a completed polygon outline.
        flood_selected (pyqtSignal):
            Emits the pixel where a flood fill starts.
        brush_stroke (pyqtSignal):
            Emits the endpoints of a brush stroke segment and whether it erases.
        polygon_drawing_changed (pyqtSignal):
            Emitted when the in-progress polygon changes.
        calibration_anchor_set (pyqtSignal):
            Emitted when the first calibration endpoint is chosen.
        calibration_line_measured (pyqtSignal):
            Emits the distance between calibration endpoints in image pixels.
        calibrating (bool):
            Whether the two-point calibration tool is active.
        annotation_anchor_set (pyqtSignal):
            Emitted when the first dimension endpoint is chosen.
        dimension_endpoints_set (pyqtSignal):
            Emitted when both endpoints are fixed and the offset can be chosen.
        annotation_placed (pyqtSignal):
            Emitted when a dimension or scale bar is committed.
        annotation_removed (pyqtSignal):
            Emitted when the removal tool deletes an annotation.
        annotation_active (bool):
            Whether an annotation tool is waiting for placement or removal.
        removing_annotation (bool):
            Whether the next image click will remove the nearest annotation.
        annotation_layer (AnnotationLayer):
            Committed annotations and their placement preview.
        drawing_polygon (bool):
            Whether the polygon has at least one entered vertex.
        can_close_polygon (bool):
            Whether the polygon has enough vertices to close.
    """

    pixel_clicked = pyqtSignal(int, int)
    roi_selected = pyqtSignal(object)
    polygon_selected = pyqtSignal(object)
    flood_selected = pyqtSignal(object)
    brush_stroke = pyqtSignal(object, object, bool)
    polygon_drawing_changed = pyqtSignal()
    calibration_anchor_set = pyqtSignal()
    calibration_line_measured = pyqtSignal(float)
    annotation_anchor_set = pyqtSignal()
    dimension_endpoints_set = pyqtSignal()
    annotation_placed = pyqtSignal()
    annotation_removed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._view = self.addViewBox(lockAspect=True, invertY=True, enableMenu=False)
        self._image = pg.ImageItem(axisOrder="row-major")
        self._overlay = pg.ImageItem(axisOrder="row-major")
        self.annotation_layer = AnnotationLayer()
        self.set_image_colours(DEFAULT_IMAGE_COLOURS)
        self._brush_border = QGraphicsEllipseItem()
        self._brush_outline = QGraphicsEllipseItem(self._brush_border)
        for item, colour, width in ((self._brush_border, "#141820", 3), (self._brush_outline, "white", 1)):
            item.setPen(pg.mkPen(colour, width=width, cosmetic=True))
            item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._brush_border.setZValue(10)
        self._brush_border.hide()
        self.set_brush_diameter(1)
        self._roi_outline = QGraphicsPathItem()
        self._roi_outline.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._roi_outline.setPen(pg.mkPen("#65dcff", width=2, style=Qt.PenStyle.DashLine, cosmetic=True))
        self._tool: SelectionTool | None = None
        self._roi_start: Pixel | None = None
        self._stroke_last: Pixel | None = None
        self._draft_roi: ROI | Polygon | None = None
        self._polygon_vertices: list[ImagePoint] = []
        self._polygon_start_marker = pg.ScatterPlotItem(size=8, brush="#65dcff")
        self._line_tool: Literal["calibration", "dimension"] | None = None
        self._line_start: QPointF | None = None
        self._pending_dimension: Dimension | None = None
        self._scale_bar: tuple[float, int, bool] | None = None
        self._removing_annotation = False
        self._calibration_line = QGraphicsLineItem()
        self._calibration_line.setPen(pg.mkPen("#ff71d4", width=2, cosmetic=True))
        self._calibration_line.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._calibration_line.hide()
        self._seed = pg.ScatterPlotItem(symbol="+", size=17, pen=pg.mkPen("white", width=2), brush=None)
        self._view.addItem(self._image)
        self._view.addItem(self._overlay)
        self._view.addItem(self.annotation_layer, ignoreBounds=True)
        self._view.addItem(self._roi_outline, ignoreBounds=True)
        self._view.addItem(self._polygon_start_marker, ignoreBounds=True)
        self._view.addItem(self._seed, ignoreBounds=True)
        self._view.addItem(self._calibration_line, ignoreBounds=True)
        self._view.addItem(self._brush_border, ignoreBounds=True)
        self.scene().sigMouseClicked.connect(self._on_click)

    def set_dark_mode(self, dark: bool) -> None:
        """Set the image view's background colour for the active theme.

        Args:
            dark (bool):
                Use the dark theme background when true.
        """
        self.setBackground("#141820" if dark else "#e5eaf1")

    def show_rgb(self, rgb: NDArray[np.uint8], *, fit: bool = False) -> None:
        """Display an RGB frame.

        Args:
            rgb (NDArray[np.uint8]):
                Frame pixels of shape ``(height, width, 3)``.

        Keyword Parameters:
            fit (bool):
                Fit the whole image to the view after displaying it.
        """
        self._image.setImage(rgb, autoLevels=False, levels=None)
        self.annotation_layer.set_extent(rgb.shape[1], rgb.shape[0])
        if fit:
            self.fit_image()

    def fit_image(self) -> None:
        """Fit the currently displayed image to the visible view."""
        if self._image.image is not None:
            self._view.setRange(rect=self._image.boundingRect(), padding=0)

    def clear_image(self) -> None:
        """Clear the image, overlays and in-progress interaction tools."""
        self._roi_start = None
        self._stroke_last = None
        self._brush_border.hide()
        self.cancel_polygon()
        self.end_annotation()
        self.end_calibration()
        self.annotation_layer.annotations.clear()
        self.annotation_layer.set_extent(0, 0)
        self._image.clear()
        self.show_regions(None)

    def set_image_colours(self, colours: dict[str, str]) -> None:
        """Set the annotation colour and the RGB values used for selection masks.

        Args:
            colours (dict[str, str]):
                Opaque colour names keyed by their image overlay role.
        """
        self._selection_colours = {
            role: (*QColor(colours[role]).getRgb()[:3], alpha)
            for role, alpha in (("trial", 155), ("accepted", 115), ("excluded", 145))
        }
        self.annotation_layer.colour = QColor(colours["annotation"])
        self.annotation_layer.update()

    def displayed_pixels(self, *, with_selection: bool = False) -> NDArray[np.uint8] | None:
        """Return the displayed RGB raster.

        Keyword Parameters:
            with_selection (bool):
                Composite the selection overlay over the RGB pixels when available.

        Returns:
            (NDArray[np.uint8] | None):
                The image pixels, or ``None`` when no frame is displayed.
        """
        rgb = self._image.image
        overlay = self._overlay.image
        if rgb is None or overlay is None or not with_selection:
            return rgb
        alpha = overlay[..., 3:4].astype(np.uint16)
        blended = (rgb * (255 - alpha) + overlay[..., :3] * alpha + 127) // 255
        return blended.astype(np.uint8)

    def show_regions(self, measurement: Measurement | None) -> None:
        """Draw included, excluded and trial regions as separate overlays.

        Args:
            measurement (Measurement | None):
                Selection model for the displayed image. Use ``None`` to clear it.
        """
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
                colours[region_id] = self._selection_colours["excluded" if region.excluded else "accepted"]
        overlay = colours[measurement.owners]
        if draft is not None:
            overlay[draft.mask] = self._selection_colours["trial"]
            if draft.seed is not None:
                x, y = draft.seed
                self._seed.setData([x + 0.5], [y + 0.5])
        self._overlay.setImage(overlay, autoLevels=False, levels=None)

    def set_selection_tool(self, tool: SelectionTool | None) -> None:
        """Choose the interactive selection tool.

        Args:
            tool (SelectionTool | None):
                Interactive tool to activate. Use ``None`` for the point tool.
        """
        if tool == self._tool:
            return
        self._tool = tool
        self._roi_start = None
        self._stroke_last = None
        self._brush_border.hide()
        self.cancel_polygon()
        self._draw_roi(self._draft_roi)
        self._update_tool_cursor()

    @property
    def calibrating(self) -> bool:
        """Report whether line calibration is active.

        Returns:
            (bool):
                Whether the view is waiting for calibration endpoints.
        """
        return self._line_tool == "calibration"

    @property
    def annotation_active(self) -> bool:
        """Report whether an annotation tool currently owns image clicks.

        Returns:
            (bool):
                Whether an annotation tool currently owns image clicks.
        """
        return self._line_tool == "dimension" or self._scale_bar is not None or self.removing_annotation

    @property
    def removing_annotation(self) -> bool:
        """Report whether the removal tool is waiting for an image click.

        Returns:
            (bool):
                Whether removal is active.
        """
        return self._removing_annotation

    def set_brush_diameter(self, diameter: int) -> None:
        """Set the pointer outline to the brush diameter in source image units.

        Args:
            diameter (int):
                Diameter in image pixels.
        """
        radius = diameter / 2
        rect = QRectF(-radius, -radius, diameter, diameter)
        self._brush_border.setRect(rect)
        self._brush_outline.setRect(rect)

    def begin_calibration(self) -> None:
        """Arm the two-click line tool while preserving the selection preview."""
        self._line_tool = "calibration"
        self._prepare_placement()

    def begin_dimension(self) -> None:
        """Wait for the measured endpoints and placement of a dimension line."""
        self._line_tool = "dimension"
        self._prepare_placement()

    def begin_remove_annotation(self) -> None:
        """Wait for a click to remove the closest committed annotation."""
        self._removing_annotation = True
        self._prepare_placement()

    def begin_scale_bar(self, width: float, thickness: int, show_length: bool) -> None:
        """Wait for placement of a horizontal scale bar.

        Args:
            width (float):
                Calibrated length in image pixels.
            thickness (int):
                Vertical thickness in image pixels.
            show_length (bool):
                Whether to label the bar with its calibrated length.
        """
        self._scale_bar = (width, thickness, show_length)
        self._prepare_placement()

    def _prepare_placement(self) -> None:
        """Reset the selection gesture and show the placement cursor."""
        self._line_start = None
        self._pending_dimension = None
        self._calibration_line.hide()
        self._roi_start = None
        self._stroke_last = None
        self._brush_border.hide()
        self.cancel_polygon()
        self._draw_roi(self._draft_roi)
        self._update_tool_cursor()

    def end_calibration(self) -> None:
        """Disarm calibration and hide the line preview."""
        self._line_tool = None
        self._line_start = None
        self._calibration_line.hide()
        self._update_tool_cursor()

    def end_annotation(self) -> None:
        """Cancel the annotation in progress and resume the selection tool."""
        if self._line_tool == "dimension":
            self._line_tool = None
            self._line_start = None
        self._pending_dimension = None
        self._scale_bar = None
        self._removing_annotation = False
        self.annotation_layer.set_preview(None)
        self._update_tool_cursor()

    def remove_last_annotation(self) -> None:
        """Remove the most recently placed annotation, if any."""
        if self.annotation_layer.annotations:
            self.annotation_layer.annotations.pop()
            self.annotation_layer.update()

    def _update_tool_cursor(self) -> None:
        """Set the cursor to suit the current selection or calibration tool."""
        if self.calibrating or self.annotation_active or self._tool is not None:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.viewport().unsetCursor()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Start an outline or brush stroke inside the image.

        Args:
            event (QMouseEvent):
                Qt mouse press event in view coordinates.
        """
        if (
            not (self.calibrating or self.annotation_active)
            and self._tool in ("rectangle", "ellipse", "brush", "eraser")
            and event.button() == Qt.MouseButton.LeftButton
        ):
            scene_pos = self.mapToScene(event.position().toPoint())
            if self._view.sceneBoundingRect().contains(scene_pos):
                pixel = self._pixel_at(scene_pos)
                if pixel is not None:
                    self.setFocus(Qt.FocusReason.MouseFocusReason)
                    if self._tool in ("brush", "eraser"):
                        self._stroke_last = pixel
                        self._update_brush_outline(scene_pos)
                        self.brush_stroke.emit(pixel, pixel, self._tool == "eraser")
                    else:
                        self._roi_start = pixel
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Update the stroke, outline or line preview during pointer movement.

        Args:
            event (QMouseEvent):
                Qt mouse movement event in view coordinates.
        """
        if self._tool in ("brush", "eraser"):
            self._update_brush_outline(self.mapToScene(event.position().toPoint()))
        if self._stroke_last is not None:
            self._extend_stroke(event)
            event.accept()
            return
        if self._line_start is not None or self._scale_bar is not None or self._pending_dimension is not None:
            scene_pos = self.mapToScene(event.position().toPoint())
            inside = self._view.sceneBoundingRect().contains(scene_pos) and self._pixel_at(scene_pos) is not None
            point = self._image.mapFromScene(scene_pos)
            if self._scale_bar is not None:
                self.annotation_layer.set_preview(self._bar_at(point) if inside else None)
            elif self._pending_dimension is not None:
                self.annotation_layer.set_preview(self._pending_dimension.at_cursor(point) if inside else None)
            else:
                line = QLineF(self._line_start, point)
                if self.calibrating and inside:
                    self._calibration_line.setLine(line)
                elif self.annotation_active:
                    self.annotation_layer.set_preview(Dimension(line) if inside and not line.isNull() else None)
        if self._roi_start is not None:
            self._draw_roi(self._roi_at(event))
            event.accept()
            return
        if self.drawing_polygon:
            scene_pos = self.mapToScene(event.position().toPoint())
            self._draw_polygon_preview(scene_pos)
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Place a dimension on its measured endpoints when Enter is pressed.

        Args:
            event (QKeyEvent):
                Key press delivered to the image view.
        """
        if (
            self._pending_dimension is not None
            and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and event.modifiers() in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.KeypadModifier)
        ):
            self._place_dimension(self._pending_dimension)
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Complete an active outline or brush stroke.

        Args:
            event (QMouseEvent):
                Qt mouse release event in view coordinates.
        """
        if self._stroke_last is not None and event.button() == Qt.MouseButton.LeftButton:
            self._extend_stroke(event)
            self._stroke_last = None
            event.accept()
            return
        if self._roi_start is not None and event.button() == Qt.MouseButton.LeftButton:
            roi = self._roi_at(event)
            self._roi_start = None
            self._draw_roi(self._draft_roi)
            if roi is not None:
                self.roi_selected.emit(roi)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        """Hide cursor previews when the pointer leaves the image view.

        Args:
            event (QEvent):
                Qt event for leaving the view.
        """
        self._brush_border.hide()
        self.annotation_layer.set_preview(None)
        super().leaveEvent(event)

    def _update_brush_outline(self, scene_pos: QPointF) -> None:
        """Centre the outline on the same pixel that receives the stroke."""
        pixel = self._pixel_at(scene_pos) if self._view.sceneBoundingRect().contains(scene_pos) else None
        if self.calibrating or self.annotation_active or pixel is None:
            self._brush_border.hide()
            return
        x, y = pixel
        self._brush_border.setPos(x + 0.5, y + 0.5)
        self._brush_border.show()

    def _extend_stroke(self, event: QMouseEvent) -> None:
        """Paint a continuous segment between consecutive brush positions."""
        pixel = self._pixel_at(self.mapToScene(event.position().toPoint()), clamp=True)
        previous = self._stroke_last
        if pixel is not None and previous is not None and pixel != previous:
            self._stroke_last = pixel
            self.brush_stroke.emit(previous, pixel, self._tool == "eraser")

    def _roi_at(self, event: QMouseEvent) -> ROI | None:
        """Build the region between the drag origin and pointer position."""
        scene_pos = self.mapToScene(event.position().toPoint())
        last = self._pixel_at(scene_pos, clamp=True)
        first, shape = self._roi_start, self._tool
        if first is None or last is None or first == last or shape not in ("rectangle", "ellipse"):
            return None
        return ROI.between(shape, first, last)

    def _draw_roi(self, roi: ROI | Polygon | None) -> None:
        """Draw the outline of the current region of interest."""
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
        """Convert a scene position to a pixel, optionally clamping to the image."""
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
        """Route an image click to the current interaction tool."""
        if event.button() != Qt.MouseButton.LeftButton:
            return
        scene_pos = event.scenePos()
        if not self._view.sceneBoundingRect().contains(scene_pos):
            return
        pixel = self._pixel_at(scene_pos)
        if pixel is None:
            return
        if self._pending_dimension is not None:
            point = self._image.mapFromScene(scene_pos)
            self._place_dimension(self._pending_dimension.at_cursor(point))
        elif self._line_tool is not None:
            self._click_line_point(self._image.mapFromScene(scene_pos))
        elif self._scale_bar is not None:
            self.annotation_layer.annotations.append(self._bar_at(self._image.mapFromScene(scene_pos)))
            self.end_annotation()
            self.annotation_placed.emit()
        elif self.removing_annotation:
            self.annotation_layer.remove_nearest(self._image.mapFromScene(scene_pos))
            self.end_annotation()
            self.annotation_removed.emit()
        elif self._tool == "polygon":
            self._click_polygon(scene_pos)
        elif self._tool == "flood":
            self.flood_selected.emit(pixel)
        elif self._tool is None:
            self.pixel_clicked.emit(*pixel)

    @property
    def drawing_polygon(self) -> bool:
        """Report whether a polygon is being drawn.

        Returns:
            (bool):
                Whether at least one polygon vertex has been entered.
        """
        return bool(self._polygon_vertices)

    @property
    def can_close_polygon(self) -> bool:
        """Report whether the active outline has enough vertices to close.

        Returns:
            (bool):
                Whether the outline has three or more vertices.
        """
        return len(self._polygon_vertices) >= 3

    def _near_polygon_start(self, scene_pos: QPointF) -> bool:
        """Check whether a scene position is close to the first vertex."""
        if not self.can_close_polygon:
            return False
        start = self._image.mapToScene(QPointF(*self._polygon_vertices[0]))
        transform = self.viewportTransform()
        return QLineF(transform.map(start), transform.map(scene_pos)).length() <= 8

    def _click_polygon(self, scene_pos: QPointF) -> None:
        """Add a polygon vertex or close the outline at its starting point."""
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
        """Draw entered vertices and the provisional edge to the pointer."""
        points = QPolygonF([QPointF(*vertex) for vertex in self._polygon_vertices])
        if cursor is not None and self._pixel_at(cursor) is not None:
            end = points[0] if self._near_polygon_start(cursor) else self._image.mapFromScene(cursor)
            points.append(end)
        path = QPainterPath()
        path.addPolygon(points)
        self._roi_outline.setPath(path)

    def close_polygon(self) -> None:
        """Emit the closed outline if there are enough vertices."""
        if self.can_close_polygon:
            polygon = Polygon(tuple(self._polygon_vertices))
            self.cancel_polygon()
            self.polygon_selected.emit(polygon)

    def cancel_polygon(self) -> None:
        """Discard the open polygon and restore the current trial outline."""
        if self.drawing_polygon:
            self._polygon_vertices.clear()
            self._polygon_start_marker.clear()
            self._draw_roi(self._draft_roi)
            self.polygon_drawing_changed.emit()

    def _bar_at(self, point: QPointF) -> ScaleBar:
        """Centre the pending bar on the pointer and keep it within the image."""
        width, thickness, show_length = self._scale_bar
        bounds = self._image.boundingRect()
        x = max(0, min(point.x() - width / 2, bounds.width() - width))
        y = max(0, min(point.y() - thickness / 2, bounds.height() - thickness))
        return QRectF(x, y, width, thickness), show_length

    def _click_line_point(self, point: QPointF) -> None:
        """Record an endpoint for calibration or for a dimension annotation."""
        if self._line_start is None:
            self._line_start = point
            if self.calibrating:
                self._calibration_line.setLine(QLineF(point, point))
                self._calibration_line.show()
                self.calibration_anchor_set.emit()
            else:
                self.annotation_anchor_set.emit()
            return
        line = QLineF(self._line_start, point)
        if line.isNull():
            return
        if self.calibrating:
            self._calibration_line.setLine(line)
            self._line_start = None
            self._line_tool = None
            self.calibration_line_measured.emit(line.length())
        else:
            self._line_start = None
            self._pending_dimension = Dimension(line)
            self.annotation_layer.set_preview(self._pending_dimension)
            self.dimension_endpoints_set.emit()

    def _place_dimension(self, dimension: Dimension) -> None:
        """Commit the line at its chosen offset and finish placement."""
        self.annotation_layer.annotations.append(dimension)
        self.end_annotation()
        self.annotation_placed.emit()


class ChannelHistograms(QWidget):
    """Overlay the channel histograms and show one editable range at a time.

    The plot uses logarithmic counts with a linear intensity axis. The four
    ranges stay visible during a colour trial. The active range can be dragged.
    With no channel active, all four ranges respond to keyboard edits.

    Attributes:
        ranges_changed (pyqtSignal):
            Emitted when a user moves or resizes an intensity range.
        CHANNELS (tuple[str, ...]):
            Display labels for red, green, blue and greyscale.
        BIN_EDGES (NDArray[np.float64]):
            Edges of the 256 histogram bins centred on integer intensities.
        CAPTION (str):
            Caption used when showing counts for the whole image.
    """

    ranges_changed = pyqtSignal()
    CHANNELS = ("R", "G", "B", "K")
    BIN_EDGES = np.arange(257) - 0.5
    CAPTION = "Colour histograms (log count)"

    def __init__(self) -> None:
        super().__init__()
        self._plots = pg.GraphicsLayoutWidget()
        self._plots.viewport().installEventFilter(self)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._caption = QLabel(self.CAPTION)
        layout.addWidget(self._caption, 0, 0)
        layout.addWidget(self._plots, 1, 0)
        layout.setRowStretch(1, 1)
        selector = QWidget()
        selector_layout = QHBoxLayout(selector)
        selector_layout.setContentsMargins(0, 6, 8, 0)
        selector_layout.setSpacing(4)
        self._channel_buttons = QButtonGroup(self)
        self._channel_buttons.setExclusive(False)
        for index, (letter, name) in enumerate(zip(self.CHANNELS, ("Red", "Green", "Blue", "Greyscale"), strict=True)):
            button = QToolButton()
            button.setText(letter)
            button.setAccessibleName(f"{name} histogram range")
            button.setToolTip(f"Edit the {name.lower()} range. Click again to deselect the channel.")
            button.setCheckable(True)
            side = max(23, button.fontMetrics().height() + 6)
            button.setFixedSize(side, side)
            self._channel_buttons.addButton(button, index)
            selector_layout.addWidget(button)
        self._channel_buttons.button(0).setChecked(True)
        self._channel_buttons.idToggled.connect(self._change_active_channel)
        layout.addWidget(selector, 1, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)

        self._plot = self._plots.addPlot(enableMenu=False)
        self._plot.setMouseEnabled(x=False, y=False)
        self._plot.hideButtons()
        self._plot.setLogMode(x=False, y=True)
        self._plot.setXRange(0, 255, padding=0.01)
        self._plot.getAxis("left").setWidth(51)
        view = self._plot.getViewBox()
        self._range_readout = pg.TextItem(anchor=(0, 1))
        # Parent directly to the ViewBox so the position is in plot pixels, outside the data transform.
        self._range_readout.setParentItem(view)
        self._range_readout.setZValue(5)
        self._range_readout.setFont(self.font())
        self._range_readout.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._range_readout.textItem.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._range_readout.setToolTip("Inclusive intensity bounds and number of accepted levels for each channel.")
        view.sigResized.connect(self._position_range_readout)
        self._curves: list[pg.PlotDataItem] = []
        self._ranges: list[pg.LinearRegionItem] = []
        self._markers: list[pg.InfiniteLine] = []
        self._image_counts: HistogramCounts | None = None
        self._setting_ranges = False
        self._selection_visible = False
        for _ in self.CHANNELS:
            self._add_channel()
        self.set_dark_mode(False)
        self.clear_selection()

    def _add_channel(self) -> None:
        """Add a channel curve and range controls to the shared plot."""
        # A step keeps an isolated nonzero bin visible between gaps at zero count.
        self._curves.append(self._plot.plot(stepMode="center", connect="finite"))
        region = pg.LinearRegionItem((0, 255), bounds=(0, 255), swapMode="sort")
        marker = pg.InfiniteLine()
        marker.setZValue(3)
        region.sigRegionChanged.connect(self._emit_change)
        self._plot.addItem(region, ignoreBounds=True)
        self._plot.addItem(marker, ignoreBounds=True)
        self._ranges.append(region)
        self._markers.append(marker)

    def set_dark_mode(self, dark: bool) -> None:
        """Update channel and range colours for the plot background.

        Args:
            dark (bool):
                Use the dark theme colours when true.
        """
        background = "#141820" if dark else "#f8fafd"
        self._plots.setBackground(background)
        self._channel_colours = (
            ("#ff8189", "#69dea9", "#81b5ff", "#cad5e6") if dark else ("#a52843", "#176a4b", "#245eb0", "#435875")
        )
        axis_colour = "#aebbd0" if dark else "#515f75"
        readout_background = pg.mkColor(background)
        readout_background.setAlpha(235)
        self._range_readout.fill = pg.mkBrush(readout_background)
        self._range_readout.setColor(axis_colour)
        self._range_readout.update()
        for side in ("left", "bottom"):
            axis = self._plot.getAxis(side)
            axis.setPen(axis_colour)
            axis.setTextPen(axis_colour)
        for index, (colour, curve, marker) in enumerate(
            zip(self._channel_colours, self._curves, self._markers, strict=True)
        ):
            curve.setPen(pg.mkPen(colour, width=1.4))
            self._channel_buttons.button(index).setStyleSheet(
                f"QToolButton {{color: {colour}; border: 1px solid {colour}; background: transparent; padding: 0;}}"
                f"QToolButton:checked {{background: {colour}; color: {background};}}"
                f"QToolButton:focus {{border: 2px solid {axis_colour};}}"
            )
            marker.setPen("white" if dark else "#132032", width=1)
        self._style_ranges()

    def set_counts(self, counts: HistogramCounts) -> None:
        """Store and display the histograms for the full image.

        Args:
            counts (HistogramCounts):
                Red, green, blue and greyscale counts in that order.
        """
        self._image_counts = counts
        self.show_sample(None)

    def clear_counts(self) -> None:
        """Clear the displayed histograms and discard the stored image counts."""
        self._image_counts = None
        self.show_sample(None)

    def show_sample(self, counts: HistogramCounts | None) -> None:
        """Display the trial's sample histograms or return to the whole image.

        Args:
            counts (HistogramCounts | None):
                Sample counts for red, green, blue and greyscale. Use ``None`` to
                restore the stored full-image counts.
        """
        if counts is None:
            self._caption.setText(self.CAPTION)
            counts = self._image_counts
        else:
            self._caption.setText(f"{self.CAPTION} · ROI sample ({counts[0].sum():,} px)")
        if counts is not None:
            for curve, values in zip(self._curves, counts, strict=True):
                curve.setData(self.BIN_EDGES, values)
        else:
            for curve in self._curves:
                curve.clear()

    def show_selection(self, bounds: Bounds, values: tuple[int, ...]) -> None:
        """Show the channel ranges and the seed marker for the active channel.

        Args:
            bounds (Bounds):
                Inclusive intensity ranges in RGB and greyscale order.
            values (tuple[int, ...]):
                Intensity at the seed in the same channel order.
        """
        self._setting_ranges = True
        for region, marker, limits, value in zip(self._ranges, self._markers, bounds, values, strict=True):
            region.setRegion(limits)
            marker.setValue(value)
        self._setting_ranges = False
        self._selection_visible = True
        self._show_active_range()
        self._update_range_readout()
        self._range_readout.show()

    def clear_selection(self) -> None:
        """Hide the ranges, seed marker and numerical readout."""
        self._selection_visible = False
        self._show_active_range()
        self._range_readout.hide()

    def _update_range_readout(self) -> None:
        """Show each channel's inclusive bounds and accepted level count."""
        entries = []
        for channel, (low, high) in zip(self.CHANNELS, self.bounds(), strict=True):
            count = high - low + 1
            unit = "level" if count == 1 else "levels"
            entries.append(f"{channel}\u00a0{low}–{high}\u00a0({count}\u00a0{unit})")
        self._range_readout.setText("    ".join(entries))
        self._position_range_readout()

    def _position_range_readout(self) -> None:
        """Keep the level readout inside the plot just above its horizontal axis."""
        bounds = self._plot.getViewBox().rect()
        inset = 4
        available_width = max(1, bounds.width() - 2 * inset)
        self._range_readout.setTextWidth(-1)
        if self._range_readout.boundingRect().width() > available_width:
            self._range_readout.setTextWidth(available_width)
        self._range_readout.setPos(bounds.left() + inset, bounds.bottom() - inset)

    def _change_active_channel(self, index: int, checked: bool) -> None:
        """Keep at most one histogram range emphasised and draggable."""
        if checked:
            with QSignalBlocker(self._channel_buttons):
                for button in self._channel_buttons.buttons():
                    if self._channel_buttons.id(button) != index:
                        button.setChecked(False)
        self._style_ranges()
        self._show_active_range()

    def _style_ranges(self) -> None:
        """Draw passive bands more faintly and behind the editable band."""
        selected = self._channel_buttons.checkedId()
        for index, (region, colour) in enumerate(zip(self._ranges, self._channel_colours, strict=True)):
            active = index == selected
            region.setMovable(active)
            region.setZValue(2 if active else 1)
            shade = pg.mkColor(colour)
            shade.setAlpha(48 if active else 15)
            region.setBrush(shade)
            hover = pg.mkColor(colour)
            hover.setAlpha(75 if active else 15)
            region.setHoverBrush(hover)
            edge = pg.mkColor(colour)
            edge.setAlpha(255 if active else 90)
            for line in region.lines:
                line.setPen(edge)

    def _show_active_range(self) -> None:
        """Show the trial bands and mark the seed on the active channel."""
        active = self._channel_buttons.checkedId() if self._selection_visible else -1
        for index, (region, marker) in enumerate(zip(self._ranges, self._markers, strict=True)):
            region.setVisible(self._selection_visible)
            marker.setVisible(index == active)
        self._plots.viewport().unsetCursor()

    def _update_hover_cursor(self, event: QMouseEvent) -> None:
        """Use PyQtGraph's drag hit order even when it throttles hover events."""
        scene_pos = self._plots.mapToScene(event.position().toPoint())
        hit = SimpleNamespace(scenePos=lambda: scene_pos)
        items = self._plots.scene().itemsNearEvent(hit, hoverable=True)
        viewport = self._plots.viewport()
        for item in items:
            if isinstance(item, (pg.InfiniteLine, pg.LinearRegionItem)) and item.isVisible() and item.movable:
                cursor = (
                    Qt.CursorShape.SizeHorCursor
                    if isinstance(item, pg.InfiniteLine)
                    else Qt.CursorShape.OpenHandCursor
                )
                viewport.setCursor(cursor)
                return
        viewport.unsetCursor()

    def eventFilter(self, watched, event: QEvent) -> bool:
        """Update the cursor over the histogram range controls.

        Args:
            watched (QObject):
                Qt object receiving the event.
            event (QEvent):
                Event being filtered.

        Returns:
            (bool):
                Whether the base Qt event filter handled the event.
        """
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
        """Read the current inclusive intensity ranges.

        Returns:
            (tuple[int, int]):
                Lower and upper red levels.
            (tuple[int, int]):
                Lower and upper green levels.
            (tuple[int, int]):
                Lower and upper blue levels.
            (tuple[int, int]):
                Lower and upper greyscale levels.
        """
        return tuple(tuple(map(round, item.getRegion())) for item in self._ranges)

    def adjust_ranges(self, *, shift: int = 0, expand: int = 0) -> None:
        """Edit the active range, or every range when no channel is active.

        Keyword Parameters:
            shift (int):
                Signed number of levels by which to move each range. Stop at
                the intensity limits while preserving its width.
            expand (int):
                Signed number of levels to add at each edge before shifting.
                A range can shrink to a single level.
        """
        if not self._selection_visible:
            return
        active = self._channel_buttons.checkedId()
        changed = False
        for index, (band, (low, high)) in enumerate(zip(self._ranges, self.bounds(), strict=True)):
            if active not in (-1, index):
                continue
            centre = (low + high) // 2
            lower = max(0, min(low - expand, centre))
            upper = min(255, max(high + expand, centre))
            offset = max(-lower, min(shift, 255 - upper))
            limits = (lower + offset, upper + offset)
            if limits != (low, high):
                with QSignalBlocker(band):
                    band.setRegion(limits)
                changed = True
        if changed:
            self._emit_change()

    def _emit_change(self) -> None:
        """Notify callers of a user-driven range edit."""
        if not self._setting_ranges:
            if self._selection_visible:
                self._update_range_readout()
            self.ranges_changed.emit()

    def closeEvent(self, event) -> None:
        """Close the plot widget before closing the histogram panel.

        Args:
            event (QCloseEvent):
                Qt close event forwarded to the panel.
        """
        self._plots.close()
        super().closeEvent(event)
