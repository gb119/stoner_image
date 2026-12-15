import numpy as np
import pytest

from stoner_image.measurement import Measurement, channel_histograms, greyscale

FULL = ((0, 255),) * 4


def test_greyscale_and_histograms_use_each_channel():
    rgb = np.array(
        [[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]], dtype=np.uint8
    )
    grey = greyscale(rgb)
    assert grey.tolist() == [[77, 149, 29, 255]]
    red, green, blue, greys = channel_histograms(rgb, grey)
    assert [(channel[0], channel[255]) for channel in (red, green, blue)] == [
        (2, 2)
    ] * 3
    assert greys[[29, 77, 149, 255]].tolist() == [1, 1, 1, 1]
    assert greys.sum() == 4


def test_four_connected_matching_and_empty_seed():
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


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
