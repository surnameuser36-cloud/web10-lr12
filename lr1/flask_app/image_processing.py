from base64 import b64encode
from io import BytesIO
from pathlib import Path
from threading import Lock

import matplotlib
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

MAX_IMAGE_PIXELS = 4_000_000
MAX_WATERMARK_PIXELS = 1_000_000

CROSS_COLORS = {
    "red": (255, 0, 0),
    "green": (0, 170, 0),
    "blue": (0, 0, 255),
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "yellow": (255, 215, 0),
    "purple": (128, 0, 128),
}

FONT_PATH = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
PLOT_LOCK = Lock()


class ImageInputError(Exception):
    pass


def read_image(stream, label, max_pixels=MAX_IMAGE_PIXELS, mode="RGB"):
    try:
        # Pillow reads the header here. Conversion decodes the pixels after the size check.
        with Image.open(stream, formats=("JPEG", "PNG")) as image:
            if image.width * image.height > max_pixels:
                raise ImageInputError(f"{label}: допустимо не более {max_pixels:,} пикселей.".replace(",", " "))
            return image.convert(mode)
    except Image.DecompressionBombError as error:
        raise ImageInputError(f"{label}: изображение слишком большое.") from error
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as error:
        raise ImageInputError(f"{label}: загрузите исправный JPEG или PNG.") from error


def draw_cross_on_image(image, cross_type, color_name):
    result = image.copy()
    draw = ImageDraw.Draw(result)

    width, height = image.size
    center_x, center_y = width // 2, height // 2
    side = min(width, height)
    main_thickness = max(3, side // 10)
    secondary_thickness = max(3, main_thickness // 2)
    short_half_length = max(10, side // 4)
    long_half_width = main_thickness // 2
    short_half_width = secondary_thickness // 2

    if cross_type == "vertical":
        long_bar = (center_x-long_half_width, 0, center_x+long_half_width, height-1)
        short_bar = (center_x-short_half_length, center_y-short_half_width,
                     center_x+short_half_length, center_y+short_half_width)
    else:
        long_bar = (0, center_y-long_half_width, width-1, center_y+long_half_width)
        short_bar = (center_x-short_half_width, center_y-short_half_length,
                     center_x+short_half_width, center_y+short_half_length)

    draw.rectangle(long_bar, fill=CROSS_COLORS[color_name])
    draw.rectangle(short_bar, fill=CROSS_COLORS[color_name])
    return result


def make_text_stamp(text, image_size):
    width, height = image_size
    font = ImageFont.truetype(str(FONT_PATH), size=max(12, min(72, min(image_size)//13)))
    stroke = max(1, font.size // 18)
    left, top, right, bottom = font.getbbox(text, stroke_width=stroke)
    stamp = Image.new("RGBA", (max(1, right-left), max(1, bottom-top)))
    ImageDraw.Draw(stamp).text(
        (-left, -top), text, font=font, fill="white", stroke_width=stroke, stroke_fill="black"
    )
    stamp.thumbnail((max(1, width*3//5), max(1, height//4)), Image.Resampling.LANCZOS)
    return stamp


def make_image_stamp(image, image_size):
    width, height = image_size
    stamp = image.copy()
    stamp.thumbnail((max(1, width//4), max(1, height//4)), Image.Resampling.LANCZOS)
    return stamp


def apply_watermark(image, stamp, position, opacity):
    canvas = image.convert("RGBA")
    mark = stamp.copy()
    mark.putalpha(mark.getchannel("A").point([round(value*opacity/100) for value in range(256)]))
    margin = min(12, image.width//20, image.height//20)
    right = image.width - mark.width - margin
    bottom = image.height - mark.height - margin
    locations = {
        "top-left": (margin, margin),
        "top-right": (right, margin),
        "center": ((image.width-mark.width)//2, (image.height-mark.height)//2),
        "bottom-left": (margin, bottom),
        "bottom-right": (right, bottom),
    }
    canvas.alpha_composite(mark, dest=locations[position])
    return canvas.convert("RGB")


def color_histograms(image):
    pixels = np.asarray(image)
    return tuple(np.bincount(channel.ravel(), minlength=256) for channel in np.moveaxis(pixels, 2, 0))


def png_url(buffer):
    return "data:image/png;base64," + b64encode(buffer.getbuffer()).decode("ascii")


def image_url(image):
    with BytesIO() as buffer:
        image.save(buffer, format="PNG")
        return png_url(buffer)


def histogram_url(counts, title, ymax):
    # Matplotlib shares internal font and rendering state across threads.
    with PLOT_LOCK, BytesIO() as buffer:
        figure = Figure(figsize=(8, 4), layout="constrained")
        FigureCanvasAgg(figure)
        axes = figure.subplots()
        for values, color, label in zip(counts, ("red", "green", "blue"), "RGB"):
            axes.step(range(256), values, where="mid", color=color, alpha=0.8, label=label)
        axes.set(title=title, xlabel="Интенсивность пикселя",
                 ylabel="Количество пикселей", xlim=(0, 255), ylim=(0, ymax))
        axes.legend()
        axes.grid(True, alpha=0.25)
        try:
            figure.savefig(buffer, format="PNG", dpi=100)
            return png_url(buffer)
        finally:
            figure.clear()
