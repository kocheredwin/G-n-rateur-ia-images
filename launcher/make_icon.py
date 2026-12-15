"""Génère launcher/icon.ico (carré arrondi bleu + « K2 »)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((8, 8, S - 8, S - 8), radius=52, fill=(18, 20, 23, 255), outline=(53, 182, 217, 255), width=10)
try:
    font = ImageFont.load_default(size=118)
except TypeError:
    font = ImageFont.load_default()
d.text((S / 2, S / 2), "K2", fill=(53, 182, 217, 255), font=font, anchor="mm")
img.save(Path(__file__).with_name("icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("icon.ico écrit")
