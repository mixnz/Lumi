import pytest

from lumi.screen.regions import (
    MAX_REGIONS,
    Region,
    RegionError,
    crop_box,
    regions_from_data,
    validate_regions,
)


def region(**kw):
    base = dict(name="dialogue", x=0.1, y=0.8, w=0.8, h=0.1, action="speak", engine="windows")
    base.update(kw)
    return Region(**base)


def test_valid_region_passes_and_name_is_stripped():
    (r,) = validate_regions([region(name="  dialogue  ")])
    assert r.name == "dialogue"


@pytest.mark.parametrize(
    "kw",
    [
        {"name": ""},
        {"name": "x" * 41},
        {"x": -0.01},
        {"y": 1.0},
        {"w": 0.004},
        {"h": 0.0},
        {"x": 0.5, "w": 0.6},
        {"y": 0.95, "h": 0.1},
        {"action": "shout"},
        {"engine": "banana"},
    ],
)
def test_invalid_regions_are_rejected(kw):
    with pytest.raises(RegionError):
        validate_regions([region(**kw)])


def test_edge_touching_region_is_valid():
    validate_regions([region(x=0.0, y=0.0, w=1.0, h=1.0)])
    validate_regions([region(x=0.5, y=0.5, w=0.5, h=0.5)])


def test_names_must_be_unique_ignoring_case():
    with pytest.raises(RegionError, match="unique"):
        validate_regions([region(name="Box"), region(name="box")])


def test_too_many_regions_are_rejected():
    many = [region(name=f"r{i}") for i in range(MAX_REGIONS + 1)]
    with pytest.raises(RegionError, match=str(MAX_REGIONS)):
        validate_regions(many)
    assert len(validate_regions(many[:MAX_REGIONS])) == MAX_REGIONS


@pytest.mark.parametrize(
    "size, expected",
    [
        ((3840, 2160), (307, 1858, 3533, 2074)),  # 0.08, 0.86 .. 0.92, 0.96
        ((1920, 1080), (154, 929, 1766, 1037)),
    ],
)
def test_crop_box_scales_ratios_to_pixels(size, expected):
    r = region(x=0.08, y=0.86, w=0.84, h=0.10)
    assert crop_box(r, *size) == expected


def test_same_ratios_give_proportional_boxes_for_other_sizes():
    r = region(x=0.25, y=0.5, w=0.5, h=0.25)
    assert crop_box(r, 800, 400) == (200, 200, 600, 300)
    assert crop_box(r, 1600, 800) == (400, 400, 1200, 600)


def test_crop_box_is_never_empty_and_stays_inside_the_frame():
    r = region(x=0.999, y=0.999, w=0.001, h=0.001)  # invalid as a stored region, but be safe
    left, top, right, bottom = crop_box(r, 100, 100)
    assert right > left and bottom > top and right <= 100 and bottom <= 100


def test_crop_box_rejects_an_empty_frame():
    with pytest.raises(ValueError):
        crop_box(region(), 0, 100)


def test_regions_from_data_validates_shape_and_defaults():
    rs = regions_from_data([{"name": "a", "x": 0, "y": 0, "w": 0.5, "h": 0.5}])
    assert rs[0].action == "speak" and rs[0].engine == "rapidocr"
    for bad in ({"name": "a"}, "text", [1], [{"name": "a", "x": "0", "y": 0, "w": 1, "h": 1}]):
        with pytest.raises(RegionError):
            regions_from_data(bad)
