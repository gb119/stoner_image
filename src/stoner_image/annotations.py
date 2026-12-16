"""Draw image-space dimensions and scale bars on a shared annotation layer."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen, QTransform
from PyQt6.QtWidgets import QGraphicsItem


@dataclass(frozen=True)
class Dimension:
    """Hold the measured segment and its dimension line's perpendicular offset.

    Attributes:
        measured (QLineF):
            Non-zero line between the measured feature endpoints in image coordinates.
        offset (float):
            Signed distance in image pixels along the segment's unit normal.
    """

    measured: QLineF
    offset: float = 0

    @property
    def normal(self) -> QPointF:
        """Return the unit vector perpendicular to the measured segment.

        Returns:
            (QPointF):
                Unit vector pointing above a segment drawn from left to right.
        """
        length = self.measured.length()
        return QPointF(self.measured.dy() / length, -self.measured.dx() / length)

    @property
    def dimension_line(self) -> QLineF:
        """Translate the measured line by the signed perpendicular offset.

        Returns:
            (QLineF):
                Parallel dimension line, passing through the measured endpoints for a zero offset.
        """
        return self.measured.translated(self.normal * self.offset)

    def at_cursor(self, point: QPointF) -> Dimension:
        """Position the parallel dimension line through the cursor.

        Args:
            point (QPointF):
                Current cursor position in image coordinates.

        Returns:
            (Dimension):
                Dimension with the same measured endpoints and a new offset.
        """
        return Dimension(self.measured, QPointF.dotProduct(point - self.measured.p1(), self.normal))


type ScaleBar = tuple[QRectF, bool]
type Annotation = Dimension | ScaleBar


class AnnotationLayer(QGraphicsItem):
    """Show annotations in source pixels and composite them into a saved image.

    The layer starts empty. A placement preview is drawn on screen only.

    Attributes:
        colour (QColor):
            Opaque foreground colour for annotations.
        annotations (list[Annotation]):
            Committed annotations in placement order.
    """

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.colour = QColor(Qt.GlobalColor.white)
        self.annotations: list[Annotation] = []
        self._bounds = QRectF()
        self._preview: Annotation | None = None
        self._scale = 0.0
        self._unit = "px"
        self._font_family = ""
        self._font_size = 0

    def set_extent(self, width: int, height: int) -> None:
        """Set the layer bounds in image pixels.

        Args:
            width (int):
                Number of image columns.
            height (int):
                Number of image rows.
        """
        bounds = QRectF(0, 0, width, height)
        if bounds != self._bounds:
            self.prepareGeometryChange()
            self._bounds = bounds
            self.update()

    def set_calibration(self, scale: float, unit: str) -> None:
        """Update annotation labels from the current calibration.

        Args:
            scale (float):
                Pixels per displayed unit, or zero for pixel labels.
            unit (str):
                Symbol of the displayed length unit.
        """
        if (scale, unit) != (self._scale, self._unit):
            self._scale, self._unit = scale, unit
            self.update()

    def set_label_font(self, family: str, size: int) -> None:
        """Set the font used for labels on screen and in exports.

        Args:
            family (str):
                Font family, or an empty string for the application default.
            size (int):
                Font size in image pixels, or zero for automatic sizing.
        """
        self._font_family, self._font_size = family, size
        self.update()

    def set_preview(self, annotation: Annotation | None) -> None:
        """Update the on-screen placement preview.

        Args:
            annotation (Annotation | None):
                Dimension or scale bar in progress, or ``None`` to hide it.
        """
        self._preview = annotation
        self.update()

    def remove_nearest(self, point: QPointF) -> None:
        """Remove the committed annotation closest to a point in the image.

        A click on an annotation's body or within its label selects it. Ties
        select the most recently placed annotation, which is drawn on top.

        Args:
            point (QPointF):
                Click position in image coordinates.
        """
        if self.annotations:
            font, outline_width = self._label_style()
            nearest = min(
                range(len(self.annotations) - 1, -1, -1),
                key=lambda index: self._distance_to_annotation(point, self.annotations[index], font, outline_width),
            )
            self.annotations.pop(nearest)
            self.update()

    def boundingRect(self) -> QRectF:
        """Return the image rectangle in layer coordinates.

        Returns:
            (QRectF):
                Rectangle covering the source image.
        """
        return QRectF(self._bounds)

    def paint(self, painter, _option, _widget=None) -> None:
        """Paint annotations and the preview into the current view.

        Args:
            painter (QPainter):
                Painter already transformed to image coordinates.
            _option (QStyleOptionGraphicsItem):
                Style options supplied by Qt.
            _widget (QWidget | None):
                Viewport supplied by Qt when available.
        """
        self._paint_annotations(painter, preview=True)

    def composite(self, image: QImage) -> None:
        """Paint committed annotations as opaque pixels onto an export image.

        Args:
            image (QImage):
                Destination image at source resolution with any selection alpha.
        """
        if self.annotations:
            painter = QPainter(image)
            try:
                self._paint_annotations(painter, preview=False)
            finally:
                painter.end()

    def _paint_annotations(self, painter: QPainter, *, preview: bool) -> None:
        """Draw the layer at its native resolution or through the view transform."""
        font, outline_width = self._label_style()
        contrast = Qt.GlobalColor.black if self.colour.lightness() >= 128 else Qt.GlobalColor.white
        outline = QPen(QColor(contrast))
        outline.setWidthF(outline_width)
        outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        annotations = self.annotations
        if preview and self._preview is not None:
            annotations = [*annotations, self._preview]
        painter.save()
        try:
            painter.setClipRect(self._bounds, Qt.ClipOperation.IntersectClip)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, preview)
            for annotation in annotations:
                for path in self._annotation_paths(annotation, font, outline_width):
                    painter.strokePath(path, outline)
                    painter.fillPath(path, self.colour)
        finally:
            painter.restore()

    def _label_style(self) -> tuple[QFont, float]:
        """Return the label font and annotation outline width in image pixels."""
        font_size = max(10, round(min(self._bounds.width(), self._bounds.height()) * 0.035))
        font = QFont()
        if self._font_family:
            font.setFamily(self._font_family)
        font.setPixelSize(self._font_size or font_size)
        font.setBold(True)
        return font, max(1, font_size / 8)

    def _annotation_paths(self, annotation: Annotation, font: QFont, outline_width: float) -> tuple[QPainterPath, ...]:
        """Build the same body and label paths for painting and for hit testing."""
        path = QPainterPath()
        if isinstance(annotation, Dimension):
            measured = annotation.measured
            dimension_line = annotation.dimension_line
            length = measured.length()
            tick_size = outline_width * 2.5
            normal = annotation.normal
            if annotation.offset < 0 or (annotation.offset == 0 and normal.y() > 0):
                normal = -normal
            tick = normal * tick_size
            path.moveTo(dimension_line.p1())
            path.lineTo(dimension_line.p2())
            for feature_end, end in ((measured.p1(), dimension_line.p1()), (measured.p2(), dimension_line.p2())):
                if annotation.offset:
                    path.moveTo(feature_end)
                    path.lineTo(end)
                path.moveTo(end - tick)
                path.lineTo(end + tick)
            stroker = QPainterPathStroker()
            stroker.setWidth(max(1, outline_width * 0.9))
            path = stroker.createStroke(path)
            anchor = dimension_line.center()
            gap = tick_size + 2
            show_length = True
        else:
            rect, show_length = annotation
            length = rect.width()
            path.addRect(rect)
            anchor = rect.center()
            gap = rect.height() / 2 + max(6, font.pixelSize() / 2)
            normal = QPointF(0, -1)
        if show_length:
            label = f"{length / self._scale:,.6g} {self._unit}" if self._scale else f"{length:,.6g} px"
            return path, self._label_path(anchor, gap, label, font, normal=normal)
        return (path,)

    def _distance_to_annotation(
        self, point: QPointF, annotation: Annotation, font: QFont, outline_width: float
    ) -> float:
        """Measure the distance to the drawn body or the readable label area."""
        body, *labels = self._annotation_paths(annotation, font, outline_width)
        if body.contains(point):
            return 0
        distance = min(
            self._distance_to_segment(point, polygon[index - 1], polygon[index])
            for polygon in body.toSubpathPolygons()
            for index in range(1, len(polygon))
        )
        if labels and not labels[0].isEmpty():
            bounds = labels[0].boundingRect()
            dx = max(bounds.left() - point.x(), point.x() - bounds.right(), 0)
            dy = max(bounds.top() - point.y(), point.y() - bounds.bottom(), 0)
            distance = min(distance, math.hypot(dx, dy))
        return max(0, distance - outline_width / 2)

    @staticmethod
    def _distance_to_segment(point: QPointF, start: QPointF, end: QPointF) -> float:
        """Measure the distance to a finite line segment in image pixels."""
        direction = end - start
        offset = point - start
        length_squared = QPointF.dotProduct(direction, direction)
        if length_squared:
            fraction = max(0, min(1, QPointF.dotProduct(offset, direction) / length_squared))
            offset -= direction * fraction
        return math.hypot(offset.x(), offset.y())

    def _label_path(self, anchor: QPointF, gap: float, label: str, font: QFont, *, normal: QPointF) -> QPainterPath:
        """Place a horizontal label to the side of the line and inside the image."""
        path = QPainterPath()
        path.addText(QPointF(), font, label)
        bounds = path.boundingRect()
        if bounds.isEmpty():
            return path
        margin = min(2, self._bounds.width() / 4, self._bounds.height() / 4)
        space = self._bounds.adjusted(margin, margin, -margin, -margin)
        factor = min(1, space.width() / bounds.width(), space.height() / bounds.height())
        path = QTransform.fromScale(factor, factor).map(path)
        bounds = path.boundingRect()
        half_width, half_height = bounds.width() / 2, bounds.height() / 2
        offset = normal * (gap + abs(normal.x()) * half_width + abs(normal.y()) * half_height)
        candidates = []
        for centre in (anchor + offset, anchor - offset):
            x = max(space.left() + half_width, min(centre.x(), space.right() - half_width))
            y = max(space.top() + half_height, min(centre.y(), space.bottom() - half_height))
            displacement = abs(x - centre.x()) + abs(y - centre.y())
            candidates.append((displacement, QPointF(x, y)))
        _, centre = min(candidates, key=lambda candidate: candidate[0])
        path.translate(centre - bounds.center())
        return path
