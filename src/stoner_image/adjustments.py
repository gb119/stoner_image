"""Adjust tone and colour in 8-bit RGB images.

The module provides manual controls and fits automatic colour correction to a
sample of reference pixels.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import PchipInterpolator

from .measurement import greyscale


def curve_values(points: list[tuple[float, float]], levels: NDArray[np.float64]) -> NDArray[np.float64]:
    """Evaluate a smooth, bounded transfer curve through its control points.

    Args:
        points (list[tuple[float, float]]):
            Input and output pairs with strictly increasing inputs from zero to one.
        levels (NDArray[np.float64]):
            Normalised input levels at which to evaluate the curve.

    Returns:
        (NDArray[np.float64]):
            Output levels clipped to the unit interval.

    Notes:
        The interpolator joins the points with shape-preserving cubic segments.
        Each segment is equivalent to a cubic Bézier with tangents derived from
        the neighbouring points.
    """
    x, y = np.asarray(points).T
    curve = PchipInterpolator(x, y)
    return np.clip(curve(np.clip(levels, 0, 1)), 0, 1)


@dataclass(frozen=True, slots=True, eq=False)
class ColourCorrection:
    """Stretch RGB and greyscale contrast using a reference sample.

    Args:
        rgb_table (NDArray[np.uint8]):
            Table of 256 output intensities for each RGB channel.
        luma_table (NDArray[np.uint8] | None):
            Optional table indexed by greyscale intensity and channel value.

    Attributes:
        rgb_table (NDArray[np.uint8]):
            Independent lookup values for red, green and blue.
        luma_table (NDArray[np.uint8] | None):
            Lookup values for the subsequent greyscale contrast stretch, if fitted.
    """

    rgb_table: NDArray[np.uint8]
    luma_table: NDArray[np.uint8] | None = None

    @classmethod
    def from_sample(cls, pixels: NDArray[np.uint8]) -> "ColourCorrection | None":
        """Fit the stretch from the pixels in the trial selection.

        Args:
            pixels (NDArray[np.uint8]):
                An array of shape ``(number_of_pixels, 3)`` in RGB order.

        Returns:
            (ColourCorrection | None):
                The fitted correction, or ``None`` if the sample has no variation.

        Notes:
            Fit each varying channel to its sampled minimum and maximum. Compare
            several additional greyscale stretches by the product of the four
            resulting intensity ranges, each increased by one.
        """
        if len(pixels) < 2:
            return None
        low, high = pixels.min(axis=0), pixels.max(axis=0)
        varies = low != high
        if not varies.any():
            return None

        # Use the identity curve for any channel with no sample contrast.
        rgb_table = _stretch_table(np.where(varies, low, 0), np.where(varies, high, 255))
        rgb = rgb_table[pixels, np.arange(3)]
        grey = greyscale(rgb)
        grey_low, grey_high = int(grey.min()), int(grey.max())
        best = cls(rgb_table)
        if grey_low == grey_high or (grey_low, grey_high) == (0, 255):
            return best

        # Evaluate greyscale stretches against both the RGB and K ranges so that
        # improving K does not come at the expense of most of the colour contrast.
        best_score = _range_score(rgb, grey)
        values = np.arange(256)
        delta = _stretch_table(grey_low, grey_high) - values
        for strength in (0.25, 0.5, 0.75, 1.0):
            table = _luma_table(values + strength * delta)
            corrected = table[grey[:, None], rgb]
            score = _range_score(corrected, greyscale(corrected))
            if score > best_score:
                best, best_score = cls(rgb_table, table), score
        return best

    def apply(self, rgb: NDArray[np.uint8]) -> NDArray[np.uint8]:
        """Apply the same correction to every pixel of the image.

        Args:
            rgb (NDArray[np.uint8]):
                Source pixels with red, green and blue on the last axis.

        Returns:
            (NDArray[np.uint8]):
                Corrected pixels with the same shape as the source array.
        """
        corrected = self.rgb_table[rgb, np.arange(3)]
        if self.luma_table is not None:
            corrected = self.luma_table[greyscale(corrected)[..., None], corrected]
        return corrected


def _stretch_table(low: int | NDArray, high: int | NDArray) -> NDArray[np.uint8]:
    """Map the supplied lower and upper levels to black and white."""
    low, high = np.asarray(low), np.asarray(high)
    values = np.arange(256).reshape((256,) + (1,) * low.ndim)
    stretched = (values - low) * 255 / (high - low)
    return np.rint(np.clip(stretched, 0, 255)).astype(np.uint8)


def _luma_table(target: NDArray[np.float64]) -> NDArray[np.uint8]:
    """Move each RGB value toward black or white to reach the target K."""
    values = np.arange(256)
    anchor = np.where(target < values, 0, 255)
    distance = values - anchor
    gain = np.divide(target - anchor, distance, out=np.ones(256), where=distance != 0)
    adjusted = anchor[:, None] + (values - anchor[:, None]) * gain[:, None]
    return np.rint(adjusted).astype(np.uint8)


def _range_score(rgb: NDArray[np.uint8], grey: NDArray[np.uint8]) -> int:
    """Score the combined spread of the RGB and greyscale intensities."""
    ranges = np.append(np.ptp(rgb, axis=0), np.ptp(grey)).astype(np.int64)
    return int(np.prod(ranges + 1))


def adjust_display(
    rgb: NDArray[np.uint8],
    *,
    brightness: int = 0,
    contrast: int = 0,
    hue: int = 0,
    saturation: int = 0,
    colour_balance: tuple[int, int, int] = (0, 0, 0),
) -> NDArray[np.uint8]:
    """Apply HSL adjustments, RGB channel gains, then brightness and contrast.

    Args:
        rgb (NDArray[np.uint8]):
            Source pixels with red, green and blue on the last axis.

    Keyword Parameters:
        brightness (int):
            Brightness offset as a percentage of the 8-bit intensity range.
        contrast (int):
            Contrast control, with 50 doubling the slope about mid-grey.
        hue (int):
            Hue rotation in degrees.
        saturation (int):
            Percentage change in chroma at fixed lightness, within the RGB gamut.
        colour_balance (tuple[int, int, int]):
            Red, green and blue gain controls. Minus 100 halves a channel and
            plus 100 doubles it.

    Returns:
        (NDArray[np.uint8]):
            Adjusted pixels, or the original array when all controls are neutral.
    """
    if hue or saturation:
        rgb = _adjust_hue_saturation(rgb, hue, saturation)

    balance_changed = any(colour_balance)
    if not (brightness or contrast or balance_changed):
        return rgb

    values = np.arange(256)
    if balance_changed:
        values = values[:, None] * np.exp2(np.asarray(colour_balance) / 100)
    values = (values - 127.5) * (2 ** (contrast / 50)) + 127.5
    table = np.clip(values + brightness * 2.55, 0, 255).astype(np.uint8)
    if balance_changed:
        return table[rgb, np.arange(3)]
    return table[rgb]


def _adjust_hue_saturation(rgb: NDArray[np.uint8], hue: int, saturation: int) -> NDArray[np.uint8]:
    """Adjust hue and chroma while preserving HSL lightness."""
    red, green, blue = np.moveaxis(rgb, -1, 0).astype(np.float32, order="C")
    highest = np.maximum(np.maximum(red, green), blue)
    lowest = np.minimum(np.minimum(red, green), blue)
    chroma = highest - lowest
    lightness = (highest + lowest) / 2
    max_chroma = 2 * np.minimum(lightness, 255 - lightness)
    adjusted_chroma = np.minimum(chroma * (1 + saturation / 100), max_chroma)
    divisor = np.where(chroma > 0, chroma, 1)

    if not hue:
        # Scaling each channel's distance from lightness preserves its hue.
        adjusted = rgb.astype(np.float32)
        adjusted -= lightness[..., None]
        adjusted *= (adjusted_chroma / divisor)[..., None]
        adjusted += lightness[..., None]
        return np.rint(adjusted, out=adjusted).astype(np.uint8)

    adjusted_highest = lightness + adjusted_chroma / 2
    sector = np.where(
        highest == red,
        green - blue,
        np.where(highest == green, 2 * divisor + blue - red, 4 * divisor + red - green),
    )
    sector /= divisor
    sector += hue / 60

    def channel(offset: int) -> NDArray[np.float32]:
        """Evaluate the channel ramp through the six hue sectors."""
        phase = sector + offset
        phase -= 6 * np.floor(phase / 6)
        weight = np.clip(np.minimum(phase, 4 - phase), 0, 1)
        return adjusted_highest - adjusted_chroma * weight

    adjusted = np.stack((channel(5), channel(3), channel(1)), axis=-1)
    return np.rint(adjusted, out=adjusted).astype(np.uint8)
