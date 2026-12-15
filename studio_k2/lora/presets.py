"""Préréglages d'entraînement selon le type de LoRA et le profil mémoire."""
from __future__ import annotations

from ..config import PROFILES

BASE = {
    "character": {"steps": 1500, "rank": 16, "resolution": 768, "lr": 1e-4, "batch": 1, "sample_prompt": "{trigger}, portrait photo, natural light"},
    "object": {"steps": 1200, "rank": 16, "resolution": 768, "lr": 1e-4, "batch": 1, "sample_prompt": "{trigger}, product photo on a table"},
    "style": {"steps": 2000, "rank": 32, "resolution": 1024, "lr": 1e-4, "batch": 1, "sample_prompt": "a landscape in the style of {trigger}"},
    "concept": {"steps": 1500, "rank": 16, "resolution": 768, "lr": 1e-4, "batch": 1, "sample_prompt": "{trigger}"},
}
LR_FACTOR = {"slow": 0.5, "normal": 1.0, "fast": 2.0}


def preset(kind: str, profile_key: str) -> dict:
    p = dict(BASE.get(kind, BASE["concept"]))
    vram = PROFILES.get(profile_key, PROFILES["16"])["vram"]
    if vram <= 12:
        p["resolution"] = min(p["resolution"], 512 if vram <= 8 else 640)
        p["rank"] = min(p["rank"], 16)
    elif vram < 24:
        p["resolution"] = min(p["resolution"], 768)
    p["speed"] = "normal"
    p["est_minutes"] = estimate_minutes(p, profile_key)
    return p


def estimate_minutes(settings: dict, profile_key: str) -> int:
    sec = PROFILES.get(profile_key, PROFILES["16"])["sec_per_step"] * 0.8
    sec *= (int(settings.get("resolution", 768)) / 768) ** 2
    sec *= 1.15 if int(settings.get("rank", 16)) > 32 else 1.0
    return max(1, round(int(settings.get("steps", 1500)) * sec / 60))
