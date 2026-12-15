"""Opérations de retouche indépendantes du moteur : masque, agrandissement (outpainting), upscale."""
from __future__ import annotations

import base64
import io

from PIL import Image, ImageFilter, ImageOps

MULT = 16


def round_up(v: int, m: int = MULT) -> int:
    return max(m, ((int(v) + m - 1) // m) * m)


def decode_mask(data_url: str, size: tuple[int, int]) -> Image.Image:
    """Masque envoyé par le pinceau (PNG, data-URL). Blanc = zone à régénérer."""
    raw = data_url.split(",", 1)[1] if "," in data_url else data_url
    m = Image.open(io.BytesIO(base64.b64decode(raw)))
    if m.mode in ("RGBA", "LA"):
        m = m.getchannel("A")
    else:
        m = m.convert("L")
    if m.size != size:
        m = m.resize(size, Image.LANCZOS)
    return m.point(lambda p: 255 if p > 24 else 0)


def prepare_outpaint(img: Image.Image, left: int, top: int, right: int, bottom: int):
    """Agrandit le canevas. Retourne (canevas, masque, (x0, y0)).

    Les dimensions finales sont des multiples de 16 (l'excédent est ajouté à droite/en bas).
    La zone ajoutée est préremplie par un étirement flouté des bords pour guider le modèle.
    """
    left, top, right, bottom = (max(0, int(v)) for v in (left, top, right, bottom))
    w, h = img.size
    new_w = round_up(w + left + right)
    new_h = round_up(h + top + bottom)
    right += new_w - (w + left + right)
    bottom += new_h - (h + top + bottom)
    # fond : l'image étirée sur tout le canevas puis très floutée
    bg = img.resize((new_w, new_h), Image.BILINEAR).filter(ImageFilter.GaussianBlur(max(new_w, new_h) // 24))
    canvas = bg.copy()
    canvas.paste(img, (left, top))
    mask = Image.new("L", (new_w, new_h), 255)
    overlap = 8  # léger recouvrement vers l'intérieur pour fondre la couture
    inner = Image.new("L", (max(1, w - 2 * overlap), max(1, h - 2 * overlap)), 0)
    mask.paste(inner, (left + overlap, top + overlap))
    return canvas, mask, (left, top)


def composite_keep_original(original: Image.Image, generated: Image.Image, mask: Image.Image, feather: int = 6) -> Image.Image:
    """Hors masque, l'image reste identique au pixel près ; la couture est adoucie."""
    if generated.size != original.size:
        generated = generated.resize(original.size, Image.LANCZOS)
    soft = mask.filter(ImageFilter.GaussianBlur(feather)) if feather else mask
    return Image.composite(generated, original, soft)


def upscale(img: Image.Image, factor: int) -> Image.Image:
    factor = 4 if int(factor) >= 4 else 2
    out = img.resize((img.width * factor, img.height * factor), Image.LANCZOS)
    return out.filter(ImageFilter.UnsharpMask(radius=1.6, percent=60, threshold=2))


def fit_side(w: int, h: int, max_side: int) -> tuple[int, int]:
    s = min(1.0, max_side / max(w, h))
    return round_up(int(w * s)), round_up(int(h * s))


def normalize_size(w: int, h: int, max_side: int) -> tuple[int, int]:
    w, h = round_up(int(w)), round_up(int(h))
    if max(w, h) > max_side:
        s = max_side / max(w, h)
        w, h = max(MULT, int(w * s) // MULT * MULT), max(MULT, int(h * s) // MULT * MULT)
    return w, h


def exif_fix(img: Image.Image) -> Image.Image:
    return ImageOps.exif_transpose(img)
