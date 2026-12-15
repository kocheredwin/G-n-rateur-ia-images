"""Moteur de démonstration : images procédurales, sans GPU ni modèle.

Sert à tester l'interface et l'enchaînement complet (file d'attente, retouche, LoRA...).
Les images sont des illustrations abstraites, PAS une génération par IA.
"""
from __future__ import annotations

import colorsys
import hashlib
import random
import textwrap
import time

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from .base import Engine, GenParams, Progress


def _seeded(*parts) -> random.Random:
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def _color(rnd: random.Random, s=(0.45, 0.8), v=(0.35, 0.85)) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb(rnd.random(), rnd.uniform(*s), rnd.uniform(*v))
    return int(r * 255), int(g * 255), int(b * 255)


def render(prompt: str, seed: int, w: int, h: int, loras=(), label: str = "DÉMO") -> Image.Image:
    rnd = _seeded(prompt, seed)
    c1, c2 = _color(rnd), _color(rnd)
    grad = Image.linear_gradient("L").rotate(rnd.choice([0, 90, 45, 135]), expand=False).resize((w, h))
    img = ImageOps.colorize(grad, c1, c2).convert("RGBA")
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(rnd.randint(4, 8)):
        r = rnd.randint(min(w, h) // 8, min(w, h) // 3)
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*_color(rnd, (0.3, 0.9), (0.5, 1.0)), rnd.randint(90, 190)))
    layer = layer.filter(ImageFilter.GaussianBlur(max(8, min(w, h) // 14)))
    img = Image.alpha_composite(img, layer).convert("RGB")
    for lo in loras:
        tint = _color(_seeded("lora", lo.get("name")), (0.5, 0.9), (0.6, 1.0))
        img = Image.blend(img, Image.new("RGB", (w, h), tint), min(0.25, 0.12 * float(lo.get("weight", 1))))
    noise = Image.effect_noise((w, h), 24).convert("RGB")
    img = Image.blend(img, noise, 0.04)
    # bandeau de texte (le prompt) pour que chaque image soit identifiable
    d = ImageDraw.Draw(img, "RGBA")
    try:
        font = ImageFont.load_default(size=max(12, min(w, h) // 36))
    except TypeError:  # Pillow ancien
        font = ImageFont.load_default()
    lines = textwrap.wrap(prompt or "(sans prompt)", width=max(18, w // max(8, min(w, h) // 42)))[:4]
    lh = font.size + 4 if hasattr(font, "size") else 14
    band = lh * (len(lines) + 1) + 16
    d.rectangle((0, h - band, w, h), fill=(0, 0, 0, 120))
    for i, ln in enumerate(lines):
        d.text((14, h - band + 8 + i * lh), ln, fill=(255, 255, 255, 235), font=font)
    d.text((14, h - lh - 8), f"{label} · seed {seed}", fill=(255, 255, 255, 150), font=font)
    return img


class MockEngine(Engine):
    name = "mock"
    simulated = True

    def __init__(self, fast: bool = False):
        self.fast = fast

    def generate(self, p: GenParams, progress: Progress) -> Image.Image:
        steps = max(1, p.steps)
        per = 0.002 if self.fast else (0.05 if p.draft else 0.045)
        for i in range(steps):
            time.sleep(per)
            progress(i + 1, steps)
        gen = render(p.prompt, p.seed, p.width, p.height, p.loras, "DÉMO" + (" · brouillon" if p.draft else ""))
        if p.init_image is not None:
            base = p.init_image.convert("RGB").resize(gen.size, Image.LANCZOS)
            if p.mask is not None:
                m = p.mask.resize(gen.size, Image.LANCZOS)
                return Image.composite(gen, base, m)
            return Image.blend(base, gen, max(0.15, min(1.0, p.strength)))
        return gen
