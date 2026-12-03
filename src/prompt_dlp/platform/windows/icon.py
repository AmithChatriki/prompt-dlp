"""The app's icon, drawn rather than shipped as an image: a sheet with two
redaction bars. Used by the tray (amber bars while paused) and, at build time,
for the installer's .ico file."""

from PIL import Image, ImageDraw

INK, PAPER, AMBER = (29, 28, 26, 255), (243, 239, 230, 255), (217, 160, 48, 255)


def draw(size: int = 64, paused: bool = False) -> Image.Image:
    s = size / 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas = ImageDraw.Draw(image)
    canvas.rectangle((8 * s, 4 * s, 56 * s, 60 * s), fill=PAPER, outline=INK, width=max(1, round(3 * s)))
    bar = AMBER if paused else INK
    canvas.rectangle((16 * s, 20 * s, 48 * s, 28 * s), fill=bar)
    canvas.rectangle((16 * s, 36 * s, 40 * s, 44 * s), fill=bar)
    return image
