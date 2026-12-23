import pytest

from lumi.capture.geometry import ClientCrop, client_crop


def test_matches_the_measured_window_with_a_title_bar():
    # M0 measurement: 904x560 frame, client area 900x500 starting at (2, 58) inside it.
    crop = client_crop(
        frame_size=(904, 560), frame_origin=(100, 100), client_origin=(102, 158), client_size=(900, 500)
    )
    assert crop == ClientCrop(left=2, top=58, width=900, height=500)


def test_borderless_window_is_the_whole_frame():
    crop = client_crop((3840, 2064), (0, 0), (0, 0), (3840, 2064))
    assert crop == ClientCrop(0, 0, 3840, 2064)


def test_crop_is_clamped_to_the_frame():
    crop = client_crop((500, 400), (0, 0), (10, 30), (600, 500))  # client claims to be larger
    assert crop == ClientCrop(10, 30, 490, 370)


def test_origin_outside_the_frame_on_the_negative_side_is_clamped():
    crop = client_crop((500, 400), (50, 50), (40, 40), (300, 200))
    assert crop == ClientCrop(0, 0, 300, 200)


@pytest.mark.parametrize(
    "client_origin, client_size",
    [((0, 0), (0, 0)), ((600, 0), (100, 100)), ((0, 500), (100, 100)), ((0, 0), (-5, 10))],
)
def test_unusable_client_geometry_falls_back_to_the_whole_frame(client_origin, client_size):
    crop = client_crop((500, 400), (0, 0), client_origin, client_size)
    assert crop == ClientCrop(0, 0, 500, 400)
