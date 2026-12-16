"""Select regions and calculate calibrated area in image coordinates.

The measurement model maintains colour histograms, a trial selection and
separate accepted or excluded regions.
"""

from dataclasses import dataclass
from math import ceil, floor
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy import ndimage

type Pixel = tuple[int, int]  # x, y
type ImagePoint = tuple[float, float]
type Bounds = tuple[tuple[int, int], ...]  # R, G, B, greyscale
type HistogramCounts = tuple[NDArray[np.intp], ...]
type ROIShape = Literal["rectangle", "ellipse"]


@dataclass(frozen=True, slots=True)
class ROI:
    """Define a rectangular or elliptical region of interest in pixel coordinates.

    Args:
        shape (ROIShape):
            Rectangle or ellipse to inscribe within the supplied edges.
        left (int):
            Inclusive left column.
        top (int):
            Inclusive top row.
        right (int):
            Exclusive right column.
        bottom (int):
            Exclusive bottom row.

    Attributes:
        shape (ROIShape):
            Region geometry.
        left (int):
            First included column of the bounding rectangle.
        top (int):
            First included row of the bounding rectangle.
        right (int):
            Column immediately to the right of the bounding rectangle.
        bottom (int):
            Row immediately below the bounding rectangle.
    """

    shape: ROIShape
    left: int
    top: int
    right: int
    bottom: int

    @classmethod
    def between(cls, shape: ROIShape, first: Pixel, last: Pixel) -> "ROI":
        """Enclose both endpoint pixels, regardless of drag direction.

        Args:
            shape (ROIShape):
                Shape of the region of interest.
            first (Pixel):
                Starting pixel as a column and row.
            last (Pixel):
                Ending pixel as a column and row.

        Returns:
            (ROI):
                Region whose bounding rectangle includes both endpoint pixels.

        Examples:
            >>> region = ROI.between("rectangle", (4, 5), (2, 3))
            >>> region.left, region.top, region.right, region.bottom
            (2, 3, 5, 6)
        """
        left, right = sorted((first[0], last[0]))
        top, bottom = sorted((first[1], last[1]))
        return cls(shape, left, top, right + 1, bottom + 1)

    def pixel_mask(self, rows: slice, columns: slice) -> NDArray[np.bool_]:
        """Mark the pixel centres inside this ROI in the supplied image crop.

        Args:
            rows (slice):
                Row interval of the crop, clipped to the region's bounding box.
            columns (slice):
                Column interval of the crop, clipped to the region's bounding box.

        Returns:
            (NDArray[np.bool_]):
                Two-dimensional mask of pixel centres inside the region.
        """
        if self.shape == "rectangle":
            return np.ones((rows.stop - rows.start, columns.stop - columns.start), dtype=bool)
        y, x = np.ogrid[rows.start : rows.stop, columns.start : columns.stop]
        normalized_x = (2 * x + 1 - self.left - self.right) / (self.right - self.left)
        normalized_y = (2 * y + 1 - self.top - self.bottom) / (self.bottom - self.top)
        return normalized_x**2 + normalized_y**2 <= 1


@dataclass(frozen=True, slots=True)
class Polygon:
    """Define a closed outline through ordered vertices in image coordinates.

    Args:
        vertices (tuple[ImagePoint, ...]):
            Vertices in drawing order as ``(x, y)`` pairs.

    Attributes:
        vertices (tuple[ImagePoint, ...]):
            Outline vertices, with the closing edge implied.
    """

    vertices: tuple[ImagePoint, ...]

    def pixel_mask(self, rows: slice, columns: slice) -> NDArray[np.bool_]:
        """Mark pixel centres inside or on the polygon boundary.

        Args:
            rows (slice):
                Row interval of the image crop.
            columns (slice):
                Column interval of the image crop.

        Returns:
            (NDArray[np.bool_]):
                Two-dimensional mask of the filled polygon within the crop.

        Notes:
            The even-odd rule determines which centres lie inside the outline.
            A centre on an edge counts as inside.
        """
        x = np.arange(columns.start, columns.stop) + 0.5
        y = np.arange(rows.start, rows.stop) + 0.5
        inside = np.zeros((y.size, x.size), dtype=bool)
        boundary = np.zeros_like(inside)
        ends = self.vertices[1:] + self.vertices[:1]
        for (x0, y0), (x1, y1) in zip(self.vertices, ends, strict=True):
            if y0 == y1:
                on_row = y == y0
                boundary[on_row] |= (min(x0, x1) <= x) & (x <= max(x0, x1))
                continue
            top, bottom = sorted((y0, y1))
            span = slice(y.searchsorted(top), y.searchsorted(bottom, side="right"))
            scan_y = y[span]
            crossing = x0 + (scan_y - y0) * (x1 - x0) / (y1 - y0)
            # Count only one end of each edge in the parity test at a vertex.
            inside[span] ^= (scan_y < bottom)[:, None] & (x < crossing[:, None])
            boundary[span] |= np.isclose(x, crossing[:, None], atol=1e-9, rtol=0)
        return inside | boundary


@dataclass(frozen=True, slots=True)
class Region:
    """Record the criteria and pixel count of a committed region.

    Args:
        seed (Pixel | None):
            Seed pixel of a colour-matched region.
        bounds (Bounds | None):
            Inclusive RGB and greyscale intensity ranges for a colour match.
        count (int):
            Number of pixels committed to the region.
        excluded (bool):
            Whether the region is excluded from the area total.
        polygon (Polygon | None):
            Outline for a manually drawn region.
        retouch (NDArray[np.int8] | None):
            Pixels manually added (1) or removed (-1) from a colour match.

    Attributes:
        seed (Pixel | None):
            Stored seed for reopening a colour-matched region.
        bounds (Bounds | None):
            Stored colour-matching ranges.
        count (int):
            Number of owned pixels, including for excluded regions.
        excluded (bool):
            Whether owned pixels are omitted from the measured area.
        polygon (Polygon | None):
            Original outline of a polygon selection.
        retouch (NDArray[np.int8] | None):
            Stored manual additions and removals to the colour match.
    """

    seed: Pixel | None
    bounds: Bounds | None
    count: int
    excluded: bool = False
    polygon: Polygon | None = None
    retouch: NDArray[np.int8] | None = None


@dataclass(slots=True)
class Draft:
    """Hold a trial selection or an edit of a committed region.

    Args:
        seed (Pixel | None):
            Seed pixel for a colour match.
        bounds (Bounds | None):
            Initial RGB and greyscale intensity ranges.
        mask (NDArray[np.bool_]):
            Initial mask in image coordinates.
        region_id (int):
            Identifier of the region being edited, or zero for a new trial.
        roi (ROI | None):
            Region used to sample colour intensities.
        sample_counts (HistogramCounts | None):
            Histograms of the sampled pixels, if available.
        polygon (Polygon | None):
            Outline used for a polygon trial.
        retouch (NDArray[np.int8] | None):
            Manual additions and removals to restore after a colour match.

    Attributes:
        seed (Pixel | None):
            Current seed pixel of the colour match.
        bounds (Bounds | None):
            Current inclusive channel ranges of the colour match.
        mask (NDArray[np.bool_]):
            Pixels in the current trial.
        region_id (int):
            Existing region identifier, or zero for a new trial.
        roi (ROI | None):
            Sampling region for a colour-by-ROI trial.
        sample_counts (HistogramCounts | None):
            Current histogram counts for the sampling region.
        polygon (Polygon | None):
            Outline for a geometry-only trial.
        retouch (NDArray[np.int8] | None):
            Manual edits to the current colour match.
    """

    seed: Pixel | None
    bounds: Bounds | None
    mask: NDArray[np.bool_]
    region_id: int = 0
    roi: ROI | None = None
    sample_counts: HistogramCounts | None = None
    polygon: Polygon | None = None
    retouch: NDArray[np.int8] | None = None


def greyscale(rgb: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Compute rounded greyscale intensities from RGB data.

    Args:
        rgb (NDArray[np.uint8]):
            Input values with the three RGB channels on the last axis.

    Returns:
        (NDArray[np.uint8]):
            One greyscale value per pixel, with the channel axis removed.

    Notes:
        Integer weights approximate BT.601 luma and are rounded to 8-bit values.
    """
    red, green, blue = np.moveaxis(rgb.astype("uint16"), -1, 0)
    return ((77 * red + 150 * green + 29 * blue + 128) >> 8).astype("uint8")


def channel_histograms(rgb: NDArray[np.uint8], grey: NDArray[np.uint8]) -> HistogramCounts:
    """Count pixels at each of the 256 intensity levels.

    Args:
        rgb (NDArray[np.uint8]):
            Pixels with the three RGB channels on the last axis.
        grey (NDArray[np.uint8]):
            Greyscale values for the same pixels.

    Returns:
        (NDArray[np.intp]):
            Red-channel counts indexed by intensity.
        (NDArray[np.intp]):
            Green-channel counts indexed by intensity.
        (NDArray[np.intp]):
            Blue-channel counts indexed by intensity.
        (NDArray[np.intp]):
            Greyscale counts indexed by intensity.
    """
    channels = (*np.moveaxis(rgb, -1, 0), grey)
    return tuple(np.bincount(channel.ravel(), minlength=256) for channel in channels)


def _sample_bounds(counts: HistogramCounts, sample_size: int) -> Bounds:
    """Use observed values after trimming 5% of the sample from each tail."""
    trim = sample_size // 20
    ranks = [trim + 1, sample_size - trim]
    return tuple(tuple(map(int, np.searchsorted(histogram.cumsum(), ranks))) for histogram in counts)


def _limit_matches(
    eligible: NDArray[np.bool_],
    rgb: NDArray[np.uint8],
    grey: NDArray[np.uint8],
    bounds: Bounds,
) -> None:
    """Remove pixels outside any channel's acceptance band."""
    for channel, (lower, upper) in zip((*np.moveaxis(rgb, -1, 0), grey), bounds, strict=True):
        if lower > 0:
            eligible &= channel >= lower
        if upper < 255:
            eligible &= channel <= upper


class Measurement:
    """Track disjoint accepted regions and one editable preview.

    Args:
        rgb (NDArray[np.uint8]):
            Non-empty image of shape ``(height, width, 3)`` in RGB order.

    Raises:
        ValueError:
            If the image is empty or does not have the expected shape or dtype.

    Attributes:
        rgb (NDArray[np.uint8]):
            Current image pixels used for selection and measurement.
        grey (NDArray[np.uint8]):
            Greyscale intensities derived from ``rgb``.
        owners (NDArray[np.int32]):
            Region identifier at each pixel, with zero for unclaimed pixels.
        regions (dict[int, Region]):
            Committed regions by identifier, including excluded regions.
        draft (Draft | None):
            Current trial selection or region edit.
        pixel_count (int):
            Count of committed pixels that contribute to measured area.
    """

    def __init__(self, rgb: NDArray[np.uint8]) -> None:
        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8 or not rgb.size:
            raise ValueError("Expected a nonempty 8-bit RGB image.")
        self.rgb = rgb
        self.grey = greyscale(rgb)
        self.owners = np.zeros(rgb.shape[:2], dtype=np.int32)
        self.regions: dict[int, Region] = {}
        self.draft: Draft | None = None
        self._next_id = 1

    @property
    def pixel_count(self) -> int:
        """Count accepted pixels that contribute to the measured area.

        Returns:
            (int):
                Total pixel count across the included regions.
        """
        return sum(region.count for region in self.regions.values() if not region.excluded)

    def values_at(self, seed: Pixel) -> tuple[int, ...]:
        """Read the four intensity values at an image pixel.

        Args:
            seed (Pixel):
                Pixel to sample as a column and row.

        Returns:
            (int):
                Red intensity.
            (int):
                Green intensity.
            (int):
                Blue intensity.
            (int):
                Greyscale intensity.
        """
        x, y = seed
        return (*map(int, self.rgb[y, x]), int(self.grey[y, x]))

    def replace_pixels(self, rgb: NDArray[np.uint8], *, preserve_trial: bool = False) -> None:
        """Update the colour data and trial while retaining committed regions.

        Args:
            rgb (NDArray[np.uint8]):
                Replacement pixels with the same shape as the current image.

        Keyword Parameters:
            preserve_trial (bool):
                Keep the current trial mask and update its ranges to fit the new
                intensities. Otherwise, recalculate the colour match.

        Raises:
            ValueError:
                If the replacement pixels have the wrong shape or dtype.
        """
        if rgb.shape != self.rgb.shape or rgb.dtype != np.uint8:
            raise ValueError("Expected 8-bit RGB pixels with the same image shape.")
        self.rgb = rgb
        self.grey = greyscale(rgb)
        draft = self.draft
        if draft is None or draft.seed is None or draft.bounds is None:
            return
        if draft.roi is not None:
            sample = self._roi_sample(draft.roi)
            if sample is not None:
                rows, columns, _, available = sample
                draft.sample_counts = channel_histograms(
                    rgb[rows, columns][available], self.grey[rows, columns][available]
                )
        if preserve_trial and draft.mask.any():
            values = np.column_stack((rgb[draft.mask], self.grey[draft.mask]))
            draft.bounds = tuple(
                zip(
                    map(int, values.min(axis=0)),
                    map(int, values.max(axis=0)),
                    strict=True,
                )
            )
        else:
            self._match_draft(draft, draft.bounds)

    def select(self, seed: Pixel) -> Draft:
        """Start a selection or reopen the region at the supplied pixel.

        Args:
            seed (Pixel):
                Image location as a column and row.

        Returns:
            (Draft):
                The active trial or the reopened region preview.

        Raises:
            ValueError:
                If the supplied pixel is outside the image.
        """
        x, y = seed
        if not (0 <= x < self.rgb.shape[1] and 0 <= y < self.rgb.shape[0]):
            raise ValueError("Seed is outside the image.")
        region_id = int(self.owners[y, x])
        if region_id:
            region = self.regions[region_id]
            self.draft = Draft(
                region.seed,
                region.bounds,
                self.owners == region_id,
                region_id,
                polygon=region.polygon,
                retouch=region.retouch.copy() if region.retouch is not None else None,
            )
        else:
            red, green, blue, _ = self.values_at(seed)
            bounds = tuple((max(0, value - 12), min(255, value + 12)) for value in (red, green, blue)) + ((0, 255),)
            self.draft = Draft(seed, bounds, np.empty((0, 0), dtype=bool))
            self.update_bounds(bounds)
        return self.draft

    def select_roi(self, roi: ROI) -> Draft | None:
        """Start a colour match from the unclaimed pixels in a region of interest.

        Args:
            roi (ROI):
                Shape to sample in image coordinates.

        Returns:
            (Draft | None):
                The sampled trial, or ``None`` if the region has no available pixels.

        Notes:
            Use the eligible sample pixel nearest the geometric centroid as the seed.
        """
        sample = self._roi_sample(roi)
        if sample is None:
            return None
        rows, columns, inside, available = sample
        sample_size = int(np.count_nonzero(available))
        if not sample_size:
            return None

        rgb, grey = self.rgb[rows, columns], self.grey[rows, columns]
        counts = channel_histograms(rgb[available], grey[available])
        bounds = _sample_bounds(counts, sample_size)
        eligible = available.copy()
        _limit_matches(eligible, rgb, grey, bounds)
        center_y, center_x = ndimage.center_of_mass(inside)
        x, y = round(center_x), round(center_y)
        if not eligible[y, x]:
            candidates_y, candidates_x = np.nonzero(eligible)
            nearest = np.argmin((candidates_y - center_y) ** 2 + (candidates_x - center_x) ** 2)
            x, y = int(candidates_x[nearest]), int(candidates_y[nearest])

        self.draft = Draft(
            (columns.start + x, rows.start + y),
            bounds,
            np.empty((0, 0), dtype=bool),
            roi=roi,
            sample_counts=counts,
        )
        self.update_bounds(bounds)
        return self.draft

    def _roi_sample(self, roi: ROI) -> tuple[slice, slice, NDArray[np.bool_], NDArray[np.bool_]] | None:
        """Crop the sampling region and find its unclaimed pixels."""
        height, width = self.owners.shape
        left, right = max(0, roi.left), min(width, roi.right)
        top, bottom = max(0, roi.top), min(height, roi.bottom)
        if left >= right or top >= bottom:
            return None
        rows, columns = slice(top, bottom), slice(left, right)
        inside = roi.pixel_mask(rows, columns)
        return rows, columns, inside, inside & (self.owners[rows, columns] == 0)

    def select_polygon(self, polygon: Polygon) -> Draft | None:
        """Preview the unclaimed pixels inside the outline.

        Args:
            polygon (Polygon):
                The outline to fill in image coordinates.

        Returns:
            (Draft | None):
                The polygon trial, or ``None`` if the outline is invalid or empty.
        """
        if len(polygon.vertices) < 3:
            return None
        vertices = np.asarray(polygon.vertices, dtype=float)
        if not np.isfinite(vertices).all() or np.linalg.matrix_rank(vertices - vertices[0]) < 2:
            return None
        height, width = self.owners.shape
        min_x, min_y = vertices.min(axis=0)
        max_x, max_y = vertices.max(axis=0)
        left, right = max(0, floor(min_x)), min(width, ceil(max_x))
        top, bottom = max(0, floor(min_y)), min(height, ceil(max_y))
        if left >= right or top >= bottom:
            return None
        rows, columns = slice(top, bottom), slice(left, right)
        inside = polygon.pixel_mask(rows, columns) & (self.owners[rows, columns] == 0)
        if not inside.any():
            return None
        mask = np.zeros_like(self.owners, dtype=bool)
        mask[rows, columns] = inside
        self.draft = Draft(None, None, mask, polygon=polygon)
        return self.draft

    def flood_preview(self, start: Pixel) -> None:
        """Add the connected space bounded by selected pixels and image edges.

        Args:
            start (Pixel):
                Column and row of an unselected pixel in the space to fill.
        """
        draft = self.draft
        available = self.owners == 0
        if draft is not None:
            available &= ~draft.mask
        x, y = start
        height, width = available.shape
        if not (0 <= x < width and 0 <= y < height and available[y, x]):
            return
        seed = np.zeros_like(available)
        seed[y, x] = True
        filled = ndimage.binary_propagation(seed, mask=available)
        if draft is None:
            self.draft = Draft(None, None, filled)
        else:
            self._edit_preview(draft, np.s_[:, :], filled, erase=False)

    def brush_preview(self, start: Pixel, end: Pixel, diameter: int, *, erase: bool = False) -> None:
        """Paint or erase along a stroke with a circular brush in image coordinates.

        Args:
            start (Pixel):
                Column and row at the start of the stroke segment.
            end (Pixel):
                Column and row at the end of the stroke segment.
            diameter (int):
                Brush diameter in image pixels.

        Keyword Parameters:
            erase (bool):
                Remove pixels from the trial instead of adding them.
        """
        draft = self.draft
        if diameter < 1 or (erase and draft is None):
            return
        radius = diameter / 2
        x, y = start
        end_x, end_y = end
        height, width = self.owners.shape
        left, right = max(0, ceil(min(x, end_x) - radius)), min(width, floor(max(x, end_x) + radius) + 1)
        top, bottom = max(0, ceil(min(y, end_y) - radius)), min(height, floor(max(y, end_y) + radius) + 1)
        if left >= right or top >= bottom:
            return
        area = np.s_[top:bottom, left:right]
        oy, ox = np.ogrid[top - y : bottom - y, left - x : right - x]
        dx, dy = end_x - x, end_y - y
        fraction = np.clip((ox * dx + oy * dy) / max(dx**2 + dy**2, 1), 0, 1)
        stroke = (ox - fraction * dx) ** 2 + (oy - fraction * dy) ** 2 <= radius**2
        owners = self.owners[area]
        available = owners == 0
        if draft is not None and draft.region_id:
            available |= owners == draft.region_id
        stroke &= available
        if erase and draft is not None:
            stroke &= draft.mask[area]
        if not stroke.any():
            return
        if draft is None:
            draft = self.draft = Draft(None, None, np.zeros_like(self.owners, dtype=bool))
        self._edit_preview(draft, area, stroke, erase=erase)

    def _edit_preview(
        self, draft: Draft, area: tuple[slice, slice], pixels: NDArray[np.bool_], *, erase: bool
    ) -> None:
        """Apply a local edit and preserve it when a colour match is recalculated."""
        draft.mask[area][pixels] = not erase
        if draft.seed is not None:
            if draft.retouch is None:
                draft.retouch = np.zeros_like(self.owners, dtype=np.int8)
            draft.retouch[area][pixels] = -1 if erase else 1

    def update_bounds(self, bounds: Bounds) -> None:
        """Preview the four-connected seed component within all channel ranges.

        Args:
            bounds (Bounds):
                Inclusive lower and upper levels for red, green, blue and greyscale.
        """
        draft = self.draft
        if draft is None or draft.seed is None or (draft.mask.size and bounds == draft.bounds):
            return
        self._match_draft(draft, bounds)

    def _match_draft(self, draft: Draft, bounds: Bounds) -> None:
        """Grow the seed into the available pixels within the intensity ranges."""
        draft.bounds = bounds
        eligible = self._available_pixels(draft.region_id)
        _limit_matches(eligible, self.rgb, self.grey, bounds)

        x, y = draft.seed
        seed = np.zeros_like(eligible)
        seed[y, x] = eligible[y, x]
        draft.mask = ndimage.binary_propagation(seed, mask=eligible) if seed[y, x] else seed
        if draft.retouch is not None:
            draft.mask |= (draft.retouch == 1) & self._available_pixels(draft.region_id)
            draft.mask &= draft.retouch != -1

    def morph_preview(self, *, dilate: bool) -> None:
        """Grow or shrink the trial by one step along shared pixel edges.

        Keyword Parameters:
            dilate (bool):
                Grow the trial when true and erode it when false.
        """
        draft = self.draft
        if draft is None or draft.seed is None or not draft.mask.any():
            return
        available = self._available_pixels(draft.region_id)
        if dilate:
            result = ndimage.binary_dilation(draft.mask)
        else:
            # Exclude locked neighbours and the image exterior from erosion.
            result = ndimage.binary_erosion(draft.mask | ~available, border_value=1)
        draft.mask = result & available

    def fill_preview(self) -> None:
        """Fill holes enclosed by the trial while respecting committed regions."""
        draft = self.draft
        if draft is not None and draft.mask.any():
            filled = ndimage.binary_fill_holes(draft.mask)
            draft.mask = filled & self._available_pixels(draft.region_id)

    def selection_alpha(self) -> NDArray[np.uint8] | None:
        """Encode the committed regions as PNG opacity.

        Returns:
            (NDArray[np.uint8] | None):
                Opacity at each pixel, or ``None`` when no regions are committed.
        """
        if not self.regions:
            return None
        opacity = np.full(max(self.regions) + 1, 64, dtype=np.uint8)
        for region_id, region in self.regions.items():
            opacity[region_id] = 26 if region.excluded else 255
        return opacity[self.owners]

    def _available_pixels(self, region_id: int) -> NDArray[np.bool_]:
        """Find unclaimed pixels and pixels already owned by the edited region."""
        available = self.owners == 0
        if region_id:
            available |= self.owners == region_id
        return available

    def accept(self, *, excluded: bool = False) -> bool:
        """Commit a non-empty preview and update the ownership map.

        Keyword Parameters:
            excluded (bool):
                Retain this region without adding its pixels to the measured area.

        Returns:
            (bool):
                Whether a non-empty selection was committed.
        """
        draft = self.draft
        if draft is None:
            return False
        count = int(np.count_nonzero(draft.mask))
        if not count:
            return False
        region_id = draft.region_id or self._next_id
        if draft.region_id:
            self.owners[self.owners == region_id] = 0
        else:
            self._next_id += 1
        self.owners[draft.mask] = region_id
        self.regions[region_id] = Region(
            draft.seed, draft.bounds, count, excluded=excluded, polygon=draft.polygon, retouch=draft.retouch
        )
        self.draft = None
        return True

    def remove(self) -> None:
        """Delete the selected region or discard a new preview."""
        draft = self.draft
        if draft is not None and draft.region_id:
            self.owners[self.owners == draft.region_id] = 0
            del self.regions[draft.region_id]
        self.draft = None

    def area(self, pixels_per_micron: float) -> float | None:
        """Calculate the accepted area in the square of the supplied length unit.

        Args:
            pixels_per_micron (float):
                Linear calibration in pixels per chosen length unit.

        Returns:
            (float | None):
                The calibrated area, or ``None`` if the supplied scale is non-positive.
        """
        if pixels_per_micron <= 0:
            return None
        return self.pixel_count / pixels_per_micron**2
