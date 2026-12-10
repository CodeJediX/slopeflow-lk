from io import BytesIO
from random import Random

from PIL import Image, ImageDraw, ImageFont


def render_gauge(water_level_cm):
    """Render a JPEG drill frame with a graduated staff and a known waterline."""
    image = Image.new("RGB", (640, 400), "#3c5149")
    draw = ImageDraw.Draw(image)
    random = Random(19)
    top, base = 50, 330
    waterline = round(base - min(100, max(0, water_level_cm)) * (base - top) / 100)
    for y in range(400):
        wet = y >= waterline
        colors = (29, 87, 91) if wet else (75, 86, 73)
        shade = random.randint(-5, 8)
        draw.line((0, y, 640, y), tuple(color + shade for color in colors))
    for _ in range(75):
        y = random.randint(waterline, 399)
        x = random.randint(0, 639)
        draw.line((x, y, x + random.randint(5, 42), y), fill="#528584")
    for _ in range(50):
        y = random.randint(0, max(1, waterline - 1))
        x = random.randint(0, 639)
        draw.point((x, y), fill="#829385")
    draw.rounded_rectangle((235, 34, 396, 354), radius=10, fill="#1b2926")
    draw.rounded_rectangle((242, 38, 390, 347), radius=7, fill="#f3e8c7")
    draw.rectangle((244, waterline, 386, 344), fill="#91aca2")
    label = ImageFont.load_default(size=17)
    for value in range(0, 101, 5):
        y = round(base - value * (base - top) / 100)
        major = value % 10 == 0
        draw.line((247, y, 296 if major else 272, y), fill="#20362e", width=3 if major else 1)
        if major:
            draw.text((301, y), str(value), fill="#182b25", font=label, anchor="lm")
    draw.text((361, 61), "cm", fill="#28392f", font=label, anchor="mm")
    if water_level_cm > 0:
        draw.line((0, waterline, 640, waterline), fill="#bee2d2", width=2)
    draw.rounded_rectangle((14, 365, 255, 390), radius=4, fill="#132b29")
    draw.text((26, 378), "SIMULATED CAMERA FEED", fill="#d4eee2",
              font=ImageFont.load_default(size=14), anchor="lm")
    jpeg = BytesIO()
    image.save(jpeg, format="JPEG", quality=86)
    return jpeg.getvalue()
