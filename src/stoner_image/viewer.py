"""PyQtGraph image, overlays, and interactive colour histograms."""

import math

import numpy as np
import pyqtgraph as pg
from numpy.typing import NDArray
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .measurement import Bounds, Measurement


class ImageView(pg.GraphicsLayoutWidget):
    """Display RGB data using image coordinates and emit pixel clicks."""

    pixel_clicked = pyqtSignal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self._view = self.addViewBox(lockAspect=True, invertY=True, enableMenu=False)
        self._image = pg.ImageItem(axisOrder="row-major")
        self._overlay = pg.ImageItem(axisOrder="row-major")
        self._seed = pg.ScatterPlotItem(
            symbol="+", size=17, pen=pg.mkPen("white", width=2), brush=None
        )
        self._view.addItem(self._image)
        self._view.addItem(self._overlay)
        self._view.addItem(self._seed, ignoreBounds=True)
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
        if measurement is None or not (measurement.regions or measurement.draft):
            self._overlay.clear()
            return

        draft = measurement.draft
        accepted = measurement.owners != 0
        overlay = np.zeros((*accepted.shape, 4), dtype=np.uint8)
        if draft is not None and draft.region_id:
            accepted &= measurement.owners != draft.region_id
        overlay[accepted] = (33, 219, 169, 115)
        if draft is not None:
            overlay[draft.mask] = (255, 184, 60, 155)
            x, y = draft.seed
            self._seed.setData([x + 0.5], [y + 0.5])
        self._overlay.setImage(overlay, autoLevels=False, levels=None)

    def _on_click(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._image.image is None:
            return
        scene_pos = event.scenePos()
        if not self._view.sceneBoundingRect().contains(scene_pos):
            return
        point = self._image.mapFromScene(scene_pos)
        x, y = math.floor(point.x()), math.floor(point.y())
        height, width = self._image.image.shape[:2]
        if 0 <= x < width and 0 <= y < height:
            self.pixel_clicked.emit(x, y)


class ChannelHistograms(QWidget):
    """Show one aligned intensity histogram and editable range per channel."""

    ranges_changed = pyqtSignal()
    CHANNELS = ("R", "G", "B", "Grey")

    def __init__(self) -> None:
        super().__init__()
        self._plots = pg.GraphicsLayoutWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Colour histograms"))
        layout.addWidget(self._plots)
        self._curves: list[pg.PlotDataItem] = []
        self._channels: list[pg.PlotItem] = []
        self._ranges: list[pg.LinearRegionItem] = []
        self._markers: list[pg.InfiniteLine] = []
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

    def set_counts(self, counts: tuple[NDArray[np.intp], ...]) -> None:
        for curve, values in zip(self._curves, counts, strict=True):
            curve.setData(values)

    def clear_counts(self) -> None:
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

    def bounds(self) -> Bounds:
        return tuple(tuple(map(round, item.getRegion())) for item in self._ranges)

    def _emit_change(self) -> None:
        if not self._setting_ranges:
            self.ranges_changed.emit()

    def closeEvent(self, event) -> None:
        self._plots.close()
        super().closeEvent(event)
