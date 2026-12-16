"""Test region matching, masking and calibrated area on synthetic images."""

import numpy as np

import pytest

from stoner_image.measurement import (
    ROI,
    Measurement,
    Polygon,
    channel_histograms,
    greyscale,
)

FULL = ((0, 255),) * 4


def test_greyscale_and_histograms_use_each_channel():
    """Bin the RGB and derived greyscale values independently."""
    rgb = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]], dtype=np.uint8)
    grey = greyscale(rgb)
    assert grey.tolist() == [[77, 149, 29, 255]]
    red, green, blue, greys = channel_histograms(rgb, grey)
    assert [(channel[0], channel[255]) for channel in (red, green, blue)] == [(2, 2)] * 3
    assert greys[[29, 77, 149, 255]].tolist() == [1, 1, 1, 1]
    assert greys.sum() == 4


def test_four_connected_matching_and_empty_seed():
    """Follow shared pixel edges and reject an ineligible seed."""
    intensities = np.array([[40, 80, 40], [40, 80, 40], [80, 40, 40]], dtype=np.uint8)
    model = Measurement(np.repeat(intensities[..., None], 3, axis=2))
    draft = model.select((0, 0))
    assert draft.mask.tolist() == [
        [True, False, False],
        [True, False, False],
        [False] * 3,
    ]
    model.update_bounds((*FULL[:3], (41, 255)))
    assert not model.accept()
    assert model.pixel_count == 0


def test_edit_and_remove_accepted_areas_without_overlap():
    """Edit and remove regions while keeping ownership disjoint."""
    intensities = np.array([[90, 90, 30, 90, 90]], dtype=np.uint8)
    model = Measurement(np.repeat(intensities[..., None], 3, axis=2))
    model.select((0, 0))
    assert model.accept()
    right = model.select((4, 0))
    model.update_bounds(FULL)
    assert right.mask.tolist() == [[False, False, True, True, True]]
    assert model.accept()
    assert model.area(2) == 1.25
    assert model.area(0) is None

    edit = model.select((3, 0))
    assert edit.seed == (4, 0)
    model.update_bounds((*FULL[:3], (90, 90)))
    assert model.pixel_count == 5
    assert model.accept()
    assert model.pixel_count == 4
    model.select((4, 0))
    model.remove()
    assert model.pixel_count == 2
    assert np.count_nonzero(model.owners) == 2


def test_excluded_region_stays_owned_and_editable_without_contributing_to_area():
    """Keep excluded pixels owned and omit them from the measured area."""
    intensities = np.array([[90, 90, 30, 90, 90]], dtype=np.uint8)
    model = Measurement(np.repeat(intensities[..., None], 3, axis=2))
    model.select((2, 0))
    assert model.accept(excluded=True)
    assert model.area(2) == 0

    included = model.select((0, 0))
    model.update_bounds(FULL)
    assert included.mask.tolist() == [[True, True, False, False, False]]
    assert model.accept()
    assert model.area(2) == 0.5

    excluded = model.select((2, 0))
    model.update_bounds(FULL)
    assert excluded.mask.tolist() == [[False, False, True, True, True]]
    assert model.accept(excluded=True)
    assert model.area(2) == 0.5

    model.select((4, 0))
    model.remove()
    assert model.area(2) == 0.5
    assert not model.owners[0, 2:].any()


def test_roi_trims_colour_outliers_and_seeds_near_the_geometric_centre():
    """Trim the colour tails and choose an eligible seed near the centre."""
    rgb = np.full((9, 9, 3), 20, dtype=np.uint8)
    rgb[1:8, 1:8] = (80, 120, 160)
    rgb[4, 4] = (230, 220, 210)
    model = Measurement(rgb)

    draft = model.select_roi(ROI.between("rectangle", (2, 2), (6, 6)))

    assert draft.bounds == ((80, 80), (120, 120), (160, 160), (113, 113))
    assert draft.sample_counts[0][[80, 230]].tolist() == [24, 1]
    assert draft.seed == (4, 3)
    assert np.count_nonzero(draft.mask) == 48
    assert draft.mask[1, 1]
    assert not draft.mask[4, 4]


def test_ellipse_excludes_outside_pixels_and_accepted_pixels_from_the_sample():
    """Sample only unclaimed pixels within the ellipse."""
    rgb = np.full((5, 5, 3), 40, dtype=np.uint8)
    rgb[::4, ::4] = 220
    rgb[2, 2] = 210
    model = Measurement(rgb)
    model.select((2, 2))
    assert model.accept()
    roi = ROI.between("ellipse", (4, 4), (0, 0))

    draft = model.select_roi(roi)

    assert draft.seed == (2, 1)
    assert draft.bounds == ((40, 40),) * 4
    assert draft.sample_counts[0].sum() == 20
    assert np.count_nonzero(draft.mask) == 20
    assert model.accept()
    previous = model.select((0, 0))
    assert model.select_roi(roi) is None
    assert model.draft is previous


def test_morphology_preserves_other_regions_and_closes_holes_at_fixed_edges():
    """Fill small holes while keeping neighbouring regions and fixed edges."""
    rgb = np.full((5, 5, 3), 90, dtype=np.uint8)
    rgb[:, 0] = 160
    rgb[2, 2] = 20
    model = Measurement(rgb)
    model.select((0, 0))
    assert model.accept()
    draft = model.select((1, 0))
    assert np.count_nonzero(draft.mask) == 19

    model.morph_preview(dilate=True)
    assert not draft.mask[:, 0].any()
    model.morph_preview(dilate=False)
    assert draft.mask[:, 1:].all()
    assert model.pixel_count == 5

    model.update_bounds(draft.bounds)
    assert draft.mask[2, 2]
    model.update_bounds(((89, 91),) * 3 + ((0, 255),))
    assert not draft.mask[2, 2]
    assert model.accept()
    assert model.pixel_count == 24


def test_fill_preview_respects_committed_pixels_and_open_gaps():
    """Fill an enclosed hole around a committed pixel and leave an open notch."""
    rgb = np.full((8, 8, 3), 10, dtype=np.uint8)
    rgb[1:7, 1:7] = 90
    rgb[3:5, 3:5] = 10
    rgb[3, 3] = 150
    rgb[1, 4] = 10
    model = Measurement(rgb)
    model.select((3, 3))
    assert model.accept(excluded=True)
    draft = model.select((1, 1))

    model.fill_preview()

    expected = np.zeros((8, 8), dtype=bool)
    expected[1:7, 1:7] = True
    expected[1, 4] = expected[3, 3] = False
    np.testing.assert_array_equal(draft.mask, expected)
    assert model.accept()
    assert model.pixel_count == 34


def test_concave_polygon_is_independent_of_colour_and_connectivity():
    """Fill a concave polygon based on geometry alone."""
    rgb = np.full((7, 7, 3), 90, dtype=np.uint8)
    rgb[2, 2] = (200, 20, 60)
    model = Measurement(rgb)
    polygon = Polygon(((1, 1), (5, 1), (5, 3), (3, 3), (3, 5), (1, 5)))
    expected = np.zeros((7, 7), dtype=bool)
    expected[1:3, 1:5] = True
    expected[3:5, 1:3] = True

    draft = model.select_polygon(polygon)
    model.update_bounds(((0, 0),) * 4)
    model.morph_preview(dilate=True)
    np.testing.assert_array_equal(draft.mask, expected)
    assert model.accept(excluded=True)
    assert model.pixel_count == 0

    reopened = model.select((2, 2))
    assert reopened.polygon == polygon
    np.testing.assert_array_equal(reopened.mask, expected)
    assert model.accept()
    assert model.pixel_count == 12


def test_polygon_is_clipped_to_image_and_preserves_claimed_pixels():
    """Clip polygon trials to the image and leave claimed pixels in place."""
    rgb = np.full((4, 5, 3), 10, dtype=np.uint8)
    rgb[1, 1] = 230
    model = Measurement(rgb)
    model.select((1, 1))
    assert model.accept(excluded=True)
    polygon = Polygon(((-1, -1), (3, -1), (3, 3), (-1, 3)))
    expected = np.zeros((4, 5), dtype=bool)
    expected[:3, :3] = True
    expected[1, 1] = False

    draft = model.select_polygon(polygon)
    np.testing.assert_array_equal(draft.mask, expected)
    assert model.select_polygon(Polygon(((0, 0), (1, 1), (2, 2)))) is None
    assert model.draft is draft
    assert model.accept()
    assert model.pixel_count == 8


def test_flood_uses_trial_and_committed_regions_as_barriers():
    """Fill connected unclaimed pixels of any colour up to all selection barriers."""
    rgb = np.zeros((5, 7, 3), dtype=np.uint8)
    rgb[0, 0] = 255
    model = Measurement(rgb)
    model.brush_preview((3, 0), (3, 4), diameter=1)
    assert model.accept(excluded=True)
    model.brush_preview((0, 2), (2, 2), diameter=1)
    assert model.accept()
    model.brush_preview((0, 1), (2, 1), diameter=1)
    model.fill_preview()
    assert model.draft.mask.sum() == 3

    model.flood_preview((0, 0))
    model.flood_preview((3, 0))
    expected = np.zeros((5, 7), dtype=bool)
    expected[:2, :3] = True
    np.testing.assert_array_equal(model.draft.mask, expected)
    assert model.accept()
    assert model.pixel_count == 9

    reopened = model.select((3, 0))
    model.brush_preview((3, 0), (3, 0), diameter=1, erase=True)
    edited = reopened.mask.copy()
    model.flood_preview((3, 0))
    np.testing.assert_array_equal(reopened.mask, edited)


def test_brush_edits_survive_colour_matching_and_reopening():
    """Reapply manual additions and removals when colour ranges change."""
    rgb = np.full((6, 7, 3), 200, dtype=np.uint8)
    rgb[:, :4] = 100
    model = Measurement(rgb)
    model.select((1, 1))
    model.brush_preview((1, 2), (1, 2), diameter=3, erase=True)
    model.brush_preview((4, 4), (6, 4), diameter=1)
    expected = model.draft.mask.copy()
    assert not expected[1:4, :3].any()
    assert expected[4, 4:].all()
    model.update_bounds(((95, 105),) * 4)
    np.testing.assert_array_equal(model.draft.mask, expected)
    assert model.accept()

    model.select((3, 0))
    model.brush_preview((1, 2), (1, 2), diameter=1)
    model.draft = None
    model.select((3, 0))
    model.update_bounds(((99, 101),) * 4)
    np.testing.assert_array_equal(model.draft.mask, expected)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
