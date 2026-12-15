"""Test manual and automatic colour adjustments on synthetic RGB pixels."""

import numpy as np

import pytest

from stoner_image.adjustments import ColourCorrection, adjust_display
from stoner_image.measurement import greyscale


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({"hue": 120}, [[0, 255, 0], [60, 100, 60], [80, 80, 80]]),
        ({"hue": -120}, [[0, 0, 255], [60, 60, 100], [80, 80, 80]]),
        ({"saturation": -100}, [[128, 128, 128], [80, 80, 80], [80, 80, 80]]),
        ({"saturation": 100}, [[255, 0, 0], [120, 40, 40], [80, 80, 80]]),
        (
            {"colour_balance": (100, 0, -100)},
            [[255, 0, 0], [200, 60, 30], [160, 80, 40]],
        ),
    ],
)
def test_adjust_display_changes_rgb_without_mutating_the_source(settings, expected):
    """Check known adjusted colours and keep the source pixels intact."""
    pixels = [[[255, 0, 0], [100, 60, 60], [80, 80, 80]]]
    rgb = np.array(pixels, dtype=np.uint8)
    assert adjust_display(rgb, **settings).tolist() == [expected]
    assert rgb.tolist() == pixels
    assert adjust_display(rgb) is rgb


def test_auto_colour_stretches_rgb_and_derived_greyscale():
    """Verify that correction can broaden both RGB and greyscale contrast."""
    pixels = np.array([[100, 120, 80], [110, 100, 82], [105, 110, 81]], dtype=np.uint8)
    correction = ColourCorrection.from_sample(pixels)
    assert correction is not None
    rgb_stretch = ColourCorrection(correction.rgb_table).apply(pixels)
    corrected = correction.apply(pixels)

    assert np.ptp(greyscale(corrected)) > np.ptp(greyscale(rgb_stretch))
    assert np.ptp(corrected, axis=0).tolist() == [255, 255, 255]
    assert np.ptp(greyscale(corrected)) == 255


def test_auto_colour_handles_flat_samples_and_channels():
    """Leave a flat sample unfitted and use an identity curve for a flat channel."""
    flat = np.full((3, 3), 80, dtype=np.uint8)
    assert ColourCorrection.from_sample(flat) is None

    pixels = np.array([[100, 120, 80], [104, 120, 84]], dtype=np.uint8)
    correction = ColourCorrection.from_sample(pixels)
    assert correction is not None
    np.testing.assert_array_equal(correction.rgb_table[:, 1], np.arange(256))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
