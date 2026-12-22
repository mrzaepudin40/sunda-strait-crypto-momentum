"""Draw the Sunda Strait Crypto Momentum avatar: a strait channel with a rising tide line.

Original artwork generated with Pillow only; deterministic output, 512x512 PNG.
"""
import math
from PIL import Image, ImageDraw

SIZE = 512
img = Image.new("RGB", (SIZE, SIZE), (7, 32, 48))
d = ImageDraw.Draw(img, "RGBA")

# Vertical depth gradient for the strait water.
for y in range(SIZE):
    t = y / SIZE
    d.line([(0, y), (SIZE, y)], fill=(int(7 + 10 * t), int(32 + 38 * t), int(48 + 52 * t)))

# Two land masses leaving a winding channel between them.
left = [(0, 0), (150, 0), (205, 120), (165, 255), (215, 390), (175, SIZE), (0, SIZE)]
right = [(SIZE, 0), (385, 0), (335, 130), (380, 260), (330, 395), (365, SIZE), (SIZE, SIZE)]
d.polygon(left, fill=(16, 74, 62))
d.polygon(right, fill=(13, 64, 70))
d.line(left[1:6], fill=(64, 190, 160), width=5)
d.line(right[1:6], fill=(64, 190, 160), width=5)

# Rising momentum tide line through the channel, with node markers.
pts = []
for i in range(121):
    x = 120 + i * 2.35
    y = 405 - i * 2.05 + 26 * math.sin(i / 11.0)
    pts.append((x, y))
d.line(pts, fill=(255, 196, 64), width=11, joint="curve")
for i in range(0, 121, 30):
    x, y = pts[i]
    d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=(255, 226, 140), outline=(120, 70, 0), width=3)

# Compass ring and north tick.
d.ellipse([196, 52, 316, 172], outline=(190, 235, 225), width=6)
d.polygon([(256, 66), (272, 122), (256, 108), (240, 122)], fill=(255, 196, 64))
d.ellipse([246, 102, 266, 122], fill=(230, 250, 245))

img.save("avatar.png")
print("wrote avatar.png", img.size)
