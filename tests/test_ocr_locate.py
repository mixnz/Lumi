import numpy as np
from PIL import Image, ImageDraw, ImageFont

from lumi.ocr.image.locate import find_lines


def font(size):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default(size=size)


def render(lines, size=(1200, 260), background=(40, 70, 50), ink=(240, 236, 220), text_size=48):
    img = Image.new("RGB", size, background)
    draw = ImageDraw.Draw(img)
    for index, text in enumerate(lines):
        draw.text((90, 30 + index * 100), text, fill=ink, font=font(text_size))
    return np.array(img)


def test_finds_one_box_around_a_single_line():
    lines = find_lines(render(["The road ahead is long, traveller."], size=(1200, 130)))
    assert len(lines) == 1
    x0, x1, y0, y1 = lines[0][0]
    assert x0 < 120 and x1 > 700  # the line spans most of the text
    assert 0 <= y0 < 40 and 70 < y1 <= 130


def test_finds_two_lines_top_to_bottom():
    lines = find_lines(render(["Stay low and keep moving toward the point.", "Watch your flank, it is risky."]))
    assert len(lines) == 2
    assert lines[0][0][2] < lines[1][0][2]


def test_smooth_background_has_no_lines():
    gradient = np.tile(np.linspace(30, 200, 1200, dtype=np.uint8), (200, 1))
    assert find_lines(np.stack([gradient] * 3, axis=2)) == []
    assert find_lines(np.full((200, 1200, 3), 128, dtype=np.uint8)) == []


def test_pale_text_on_a_bright_background_is_found():
    lines = find_lines(render(["Light on a bright sky"], size=(1200, 130), background=(235, 225, 190), ink=(255, 255, 250)))
    assert len(lines) == 1


def test_a_tiny_crop_has_no_lines():
    assert find_lines(np.zeros((4, 4, 3), dtype=np.uint8)) == []


def test_boxes_stay_inside_a_large_crop():
    big = render(["Large capture of a subtitle line"], size=(3000, 300), text_size=120)
    for candidates in find_lines(big):
        for x0, x1, y0, y1 in candidates:
            assert 0 <= x0 < x1 <= 3000 and 0 <= y0 < y1 <= 300


def glare_with_text(text):
    """Grainy dark embers on the left, blown-out light on the right, white text with a dark shadow across both."""
    rng = np.random.default_rng(3)
    ramp = np.clip((np.arange(1200) - 450) * 0.8, 0, 225)
    scene = np.tile(ramp, (130, 1))
    grain = np.kron(rng.random((33, 300)), np.ones((4, 4)))[:130]
    scene = scene + grain * np.where(ramp < 100, 90.0, 8.0) + 8
    img = Image.fromarray(np.clip(scene, 0, 255).astype(np.uint8)).convert("RGB")
    draw = ImageDraw.Draw(img)
    draw.text((562, 42), text, fill=(30, 20, 10), font=font(40))
    draw.text((560, 40), text, fill=(255, 255, 255), font=font(40))
    return np.array(img)


def test_text_on_a_grainy_glare_still_gets_a_box_of_its_own():
    lines = find_lines(glare_with_text("The ring was shattered."))
    assert any(y1 - y0 < 90 and 480 < x0 < 580 and x1 > 900 for line in lines for x0, x1, y0, y1 in line)
