"""Measure a screenshot against the color and composition rules. Pure: takes an image, reads no files.

Squint test: the screenshot is shrunk to WIDTH and reduced to luminance. The contrast map is the difference between a
small and a large Gaussian blur, so fine detail disappears and large light-dark differences remain. An area's score is
the mean of that map over a WINDOW-sized square.
"""
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

# The radii, window and k come from tests/fixtures/ui: there the lowest passing ratio is 1.67 and the highest failing
# one 1.18.
WIDTH = 320
SMALL_BLUR, LARGE_BLUR = 4, 24  # Gaussian radius at WIDTH
WINDOW = 16  # half the side of an area window at WIDTH
MIN_RATIO = 1.4  # k: focus score over the strongest area outside the focus box
# Background colorfulness is chroma, the largest minus the smallest RGB channel: HSV saturation divides by brightness and
# calls a near-black navy saturated. Screenshots that look neutral reach 0.114, clearly colored ones start at 0.161.
MAX_BACKGROUND_CHROMA = 0.14
ACCENT_SATURATION, ACCENT_VALUE = 0.45, 0.5
MAX_ACCENT_PERCENT = 10


@dataclass
class Result:
    peak_in_focus: bool
    ratio: float
    background_chroma: float
    accent_percent: float

    @property
    def failures(self) -> list[str]:
        out = []
        if not self.peak_in_focus:
            out.append("squint: the strongest contrast is outside the focus box")
        if self.ratio < MIN_RATIO:
            out.append(f"squint: the focus box scores {self.ratio:.2f} times its strongest rival, needs {MIN_RATIO}")
        if self.background_chroma >= MAX_BACKGROUND_CHROMA:
            out.append(f"background: chroma {self.background_chroma:.2f}, needs under {MAX_BACKGROUND_CHROMA}")
        if self.accent_percent > MAX_ACCENT_PERCENT:
            out.append(f"accent: {self.accent_percent:.1f}% of the pixels outside the focus box, at most "
                       f"{MAX_ACCENT_PERCENT}%")
        return out

    @property
    def passed(self) -> bool:
        return not self.failures


def _squint(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[bool, float]:
    scale = WIDTH / image.width
    size = (WIDTH, max(1, round(image.height * scale)))
    luminance = image.convert("L").resize(size, Image.Resampling.BOX)
    contrast = ImageChops.difference(luminance.filter(ImageFilter.GaussianBlur(SMALL_BLUR)),
                                     luminance.filter(ImageFilter.GaussianBlur(LARGE_BLUR)))
    areas = contrast.filter(ImageFilter.BoxBlur(WINDOW))

    # Windows centred within LARGE_BLUR of the box belong to the focus: the box's own blur halo reaches that far.
    x, y, w, h = box
    focus = Image.new("L", size, 0)
    ImageDraw.Draw(focus).rectangle((int(x * scale) - LARGE_BLUR, int(y * scale) - LARGE_BLUR,
                                     int((x + w) * scale) + LARGE_BLUR, int((y + h) * scale) + LARGE_BLUR), fill=255)
    outside = ImageChops.invert(focus)

    def peak(im: Image.Image, mask: Image.Image | None = None) -> int:
        if mask is not None:
            im = ImageChops.multiply(im, mask)
        return im.getextrema()[1]

    top = peak(contrast)
    inside, rival = peak(areas, focus), peak(areas, outside)
    ratio = inside / rival if rival else (float("inf") if inside else 0.0)
    return top > 0 and peak(contrast, focus) == top, ratio


def measure(image: Image.Image, box: tuple[int, int, int, int]) -> Result:
    """`box` is the focus target as (x, y, width, height) in image pixels."""
    x, y, w, h = box
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > image.width or y + h > image.height:
        raise ValueError(f"focus box {box} is not inside the {image.width}x{image.height} screenshot")
    if (w, h) == image.size:
        raise ValueError("focus box covers the whole screenshot")
    image = image.convert("RGB")
    outside = Image.new("L", image.size, 255)
    ImageDraw.Draw(outside).rectangle((x, y, x + w - 1, y + h - 1), fill=0)

    red, green, blue = image.split()
    chroma = ImageChops.subtract(ImageChops.lighter(ImageChops.lighter(red, green), blue),
                                 ImageChops.darker(ImageChops.darker(red, green), blue))
    background = ImageStat.Stat(chroma, outside).mean[0] / 255
    # The HSV value floor keeps dark pixels out of the accent count.
    _, saturation, value = image.convert("HSV").split()
    accent = ImageChops.darker(saturation.point(lambda s: 255 if s > ACCENT_SATURATION * 255 else 0),
                               value.point(lambda v: 255 if v > ACCENT_VALUE * 255 else 0))
    accent_percent = ImageStat.Stat(accent, outside).mean[0] / 255 * 100

    return Result(*_squint(image, box), background, accent_percent)
