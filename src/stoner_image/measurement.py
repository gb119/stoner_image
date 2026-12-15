"""Connected pixel selection and calibrated area in image coordinates."""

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
    """A shape in image coordinates, with exclusive right and bottom edges."""

    shape: ROIShape
    left: int
    top: int
    right: int
    bottom: int

    @classmethod
    def between(cls, shape: ROIShape, first: Pixel, last: Pixel) -> "ROI":
        """Enclose both endpoint pixels, regardless of drag direction."""
        left, right = sorted((first[0], last[0]))
        top, bottom = sorted((first[1], last[1]))
        return cls(shape, left, top, right + 1, bottom + 1)

    def pixel_mask(self, rows: slice, columns: slice) -> NDArray[np.bool_]:
        """Mark the pixel centres inside this ROI in the given image crop."""
        if self.shape == "rectangle":
            return np.ones(
                (rows.stop - rows.start, columns.stop - columns.start), dtype=bool
            )
        y, x = np.ogrid[rows.start : rows.stop, columns.start : columns.stop]
        normalized_x = (2 * x + 1 - self.left - self.right) / (self.right - self.left)
        normalized_y = (2 * y + 1 - self.top - self.bottom) / (self.bottom - self.top)
        return normalized_x**2 + normalized_y**2 <= 1


@dataclass(frozen=True, slots=True)
class Polygon:
    """A closed outline through ordered vertices in image coordinates."""

    vertices: tuple[ImagePoint, ...]

    def pixel_mask(self, rows: slice, columns: slice) -> NDArray[np.bool_]:
        """Fill pixel centres by the even-odd rule and include centres on edges."""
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
    """Selection criteria and pixel count for a committed region."""

    seed: Pixel | None
    bounds: Bounds | None
    count: int
    excluded: bool = False
    polygon: Polygon | None = None


@dataclass(slots=True)
class Draft:
    """Pending preview for a fresh selection or a committed region edit."""

    seed: Pixel | None
    bounds: Bounds | None
    mask: NDArray[np.bool_]
    region_id: int = 0
    roi: ROI | None = None
    sample_counts: HistogramCounts | None = None
    polygon: Polygon | None = None


def greyscale(rgb: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Compute rounded BT.601 luma using integer coefficients."""
    red, green, blue = np.moveaxis(rgb.astype("uint16"), -1, 0)
    return ((77 * red + 150 * green + 29 * blue + 128) >> 8).astype("uint8")


def channel_histograms(
    rgb: NDArray[np.uint8], grey: NDArray[np.uint8]
) -> HistogramCounts:
    """Count pixels at each of the 256 intensities in each channel."""
    channels = (*np.moveaxis(rgb, -1, 0), grey)
    return tuple(np.bincount(channel.ravel(), minlength=256) for channel in channels)


def _sample_bounds(counts: HistogramCounts, sample_size: int) -> Bounds:
    """Use observed values after trimming 5% of the sample from each tail."""
    trim = sample_size // 20
    ranks = [trim + 1, sample_size - trim]
    return tuple(
        tuple(map(int, np.searchsorted(histogram.cumsum(), ranks)))
        for histogram in counts
    )


def _limit_matches(
    eligible: NDArray[np.bool_],
    rgb: NDArray[np.uint8],
    grey: NDArray[np.uint8],
    bounds: Bounds,
) -> None:
    """Remove pixels outside any channel's acceptance band."""
    for channel, (lower, upper) in zip(
        (*np.moveaxis(rgb, -1, 0), grey), bounds, strict=True
    ):
        if lower > 0:
            eligible &= channel >= lower
        if upper < 255:
            eligible &= channel <= upper


class Measurement:
    """Track disjoint accepted regions and one editable preview."""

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
        """Count accepted pixels that contribute to the measured area."""
        return sum(
            region.count for region in self.regions.values() if not region.excluded
        )

    def values_at(self, seed: Pixel) -> tuple[int, ...]:
        x, y = seed
        return (*map(int, self.rgb[y, x]), int(self.grey[y, x]))

    def select(self, seed: Pixel) -> Draft:
        """Start a new selection or restore the criteria for a clicked region."""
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
            )
        else:
            red, green, blue, _ = self.values_at(seed)
            bounds = tuple(
                (max(0, value - 12), min(255, value + 12))
                for value in (red, green, blue)
            ) + ((0, 255),)
            self.draft = Draft(seed, bounds, np.empty((0, 0), dtype=bool))
            self.update_bounds(bounds)
        return self.draft

    def select_roi(self, roi: ROI) -> Draft | None:
        """Sample unclaimed ROI pixels and seed the match near its geometric centroid."""
        height, width = self.owners.shape
        left, right = max(0, roi.left), min(width, roi.right)
        top, bottom = max(0, roi.top), min(height, roi.bottom)
        if left >= right or top >= bottom:
            return None
        rows, columns = slice(top, bottom), slice(left, right)
        inside = roi.pixel_mask(rows, columns)
        available = inside & (self.owners[rows, columns] == 0)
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
            nearest = np.argmin(
                (candidates_y - center_y) ** 2 + (candidates_x - center_x) ** 2
            )
            x, y = int(candidates_x[nearest]), int(candidates_y[nearest])

        self.draft = Draft(
            (left + x, top + y),
            bounds,
            np.empty((0, 0), dtype=bool),
            roi=roi,
            sample_counts=counts,
        )
        self.update_bounds(bounds)
        return self.draft

    def select_polygon(self, polygon: Polygon) -> Draft | None:
        """Preview the unclaimed pixels inside the outline."""
        if len(polygon.vertices) < 3:
            return None
        vertices = np.asarray(polygon.vertices, dtype=float)
        if (
            not np.isfinite(vertices).all()
            or np.linalg.matrix_rank(vertices - vertices[0]) < 2
        ):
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

    def update_bounds(self, bounds: Bounds) -> None:
        """Preview the four-connected seed component within all channel ranges."""
        draft = self.draft
        if (
            draft is None
            or draft.seed is None
            or (draft.mask.size and bounds == draft.bounds)
        ):
            return
        draft.bounds = bounds
        eligible = self._available_pixels(draft.region_id)
        _limit_matches(eligible, self.rgb, self.grey, bounds)

        x, y = draft.seed
        seed = np.zeros_like(eligible)
        if eligible[y, x]:
            seed[y, x] = True
            draft.mask = ndimage.binary_propagation(seed, mask=eligible)
        else:
            draft.mask = seed

    def morph_preview(self, *, dilate: bool) -> None:
        """Grow or shrink the draft by one four-connected pixel."""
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

    def _available_pixels(self, region_id: int) -> NDArray[np.bool_]:
        available = self.owners == 0
        if region_id:
            available |= self.owners == region_id
        return available

    def accept(self, *, excluded: bool = False) -> bool:
        """Commit a nonempty preview and update the ownership map."""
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
            draft.seed, draft.bounds, count, excluded=excluded, polygon=draft.polygon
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
        """Return the accepted area in square micrometres when calibrated."""
        if pixels_per_micron <= 0:
            return None
        return self.pixel_count / pixels_per_micron**2
