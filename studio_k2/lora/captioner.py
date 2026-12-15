"""Légendes automatiques. Sans modèle de vision configuré : description simple (orientation, tons, luminosité).
Avec `captioner.model` (modèle image→texte de transformers) : légende générée par le modèle."""
from __future__ import annotations

from PIL import Image

_pipe = None
_pipe_name = ""


def _heuristic(path: str) -> str:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    r, g, b = im.resize((1, 1), Image.BOX).getpixel((0, 0))
    lum = (r + g + b) / 3
    orient = "square framing" if abs(w - h) < min(w, h) * 0.1 else ("landscape orientation" if w > h else "portrait orientation")
    tone = "warm tones" if r > b + 12 else ("cool tones" if b > r + 12 else "neutral tones")
    light = "bright" if lum > 150 else ("dark" if lum < 80 else "balanced exposure")
    return f"a photo, {orient}, {tone}, {light}"


def caption_image(path: str, model: str = "") -> str:
    global _pipe, _pipe_name
    if model:
        try:
            from transformers import pipeline  # type: ignore

            if _pipe is None or _pipe_name != model:
                _pipe = pipeline("image-to-text", model=model)
                _pipe_name = model
            out = _pipe(Image.open(path).convert("RGB"), max_new_tokens=60)
            text = (out[0].get("generated_text") or "").strip()
            if text:
                return text
        except Exception:  # noqa: BLE001
            pass
    return _heuristic(path)
