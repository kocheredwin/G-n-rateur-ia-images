"""Configuration : valeurs par défaut + config.json (réglages utilisateur) + variables d'environnement."""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def home() -> Path:
    """Dossier des données utilisateur (config, images, LoRA). Surchargeable avec STUDIO_K2_HOME."""
    h = os.environ.get("STUDIO_K2_HOME")
    return Path(h) if h else ROOT

# Profils mémoire : le « Profil 16 Go » de la barre d'état en est un.
PROFILES = {
    "6": {"label": "6 Go", "vram": 6, "offload": "sequential", "quantize": "4bit", "max_side": 1024, "sec_per_step": 25.0},
    "8": {"label": "8 Go", "vram": 8, "offload": "sequential", "quantize": "4bit", "max_side": 1024, "sec_per_step": 6.0},
    "12": {"label": "12 Go", "vram": 12, "offload": "model", "quantize": "4bit", "max_side": 1280, "sec_per_step": 4.0},
    "16": {"label": "16 Go", "vram": 16, "offload": "model", "quantize": "8bit", "max_side": 1536, "sec_per_step": 2.5},
    "24": {"label": "24 Go", "vram": 24, "offload": "none", "quantize": "8bit", "max_side": 2048, "sec_per_step": 1.8},
    "32": {"label": "32 Go", "vram": 32, "offload": "none", "quantize": "none", "max_side": 2048, "sec_per_step": 1.2},
}

# Modèles proposés dans le sélecteur. Krea 2 : Turbo (8 étapes, sans CFG) pour générer ; les LoRA
# s'entraînent sur Krea-2-Raw puis s'appliquent sur Turbo (recommandation officielle de Krea).
MODELS = {
    "krea2": {
        "label": "Krea 2", "params": "12 milliards de paramètres", "id": "krea/Krea-2-Turbo", "train_id": "krea/Krea-2-Raw",
        "dtype": "bfloat16", "quantize": "auto", "long_side": 1024, "arch": "",
        "quality": {"steps": 8, "guidance": 0.0}, "draft": {"steps": 4, "guidance": 0.0, "scale": 0.5},
        "hint": "Qualité maximale. Sur une carte de 6 Go : très lent (plusieurs minutes par image).",
    },
    "sdxl-fast": {
        "label": "SDXL rapide", "params": "SDXL Turbo, 1 à 4 étapes", "id": "stabilityai/sdxl-turbo", "train_id": "stabilityai/stable-diffusion-xl-base-1.0",
        "dtype": "float16", "quantize": "none", "long_side": 768, "arch": "sdxl", "max_offload": "model",
        "quality": {"steps": 4, "guidance": 0.0}, "draft": {"steps": 1, "guidance": 0.0, "scale": 0.5},
        "hint": "Quelques secondes par image, tient dans 6 Go. Qualité inférieure à Krea 2.",
    },
}


def model_patch(key: str) -> dict:
    """Réglages plats à appliquer pour passer sur le modèle `key` (voir Config.update)."""
    m = MODELS[key]
    return {
        "model.key": key, "model.id": m["id"], "model.train_id": m["train_id"], "model.path": "", "model.label": m["label"], "model.params": m["params"],
        "model.dtype": m["dtype"], "model.quantize": m["quantize"], "model.long_side": m["long_side"], "trainer.arch": m["arch"],
        "generation.quality.steps": m["quality"]["steps"], "generation.quality.guidance": m["quality"]["guidance"],
        "generation.draft.steps": m["draft"]["steps"], "generation.draft.guidance": m["draft"]["guidance"], "generation.draft.scale": m["draft"]["scale"],
    }


DEFAULTS: dict = {
    "engine": "auto",  # auto | mock | diffusers
    "data_dir": "data",
    "loras_dir": "",  # vide = <data_dir>/loras
    "profile": "auto",  # auto | 6 | 8 | 12 | 16 | 24 | 32
    "model": {
        "key": "krea2",
        "id": "krea/Krea-2-Turbo",
        "train_id": "krea/Krea-2-Raw",
        "path": "",
        "label": "Krea 2",
        "params": "12 milliards de paramètres",
        "dtype": "bfloat16",
        "quantize": "auto",  # auto = selon le profil mémoire ; none = jamais
        "long_side": 1024,
    },
    "generation": {
        "quality": {"steps": 8, "guidance": 0.0},
        "draft": {"steps": 4, "guidance": 0.0, "scale": 0.5},
    },
    "trainer": {"kind": "auto", "ai_toolkit_path": "", "command": "", "model_path": "", "arch": "", "extra": {}},
    "captioner": {"model": ""},
    "hf": {"token": ""},  # jeton Hugging Face (modèles protégés comme Krea 2) ; reste dans config.json sur ce PC
    "server": {"host": "127.0.0.1", "port": 7860},
}

# Clés modifiables depuis l'interface (roue de réglages).
EDITABLE = {
    "engine", "profile",
    "model.key", "model.id", "model.train_id", "model.path", "model.label", "model.params", "model.dtype", "model.quantize", "model.long_side",
    "generation.quality.steps", "generation.quality.guidance",
    "generation.draft.steps", "generation.draft.guidance", "generation.draft.scale",
    "trainer.kind", "trainer.ai_toolkit_path", "trainer.command", "trainer.model_path", "trainer.arch",
    "captioner.model", "hf.token",
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _flatten(d: dict, prefix: str = "") -> dict:
    flat = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and key not in ("trainer.extra",):
            flat.update(_flatten(v, key + "."))
        else:
            flat[key] = v
    return flat


def _unflatten(flat: dict) -> dict:
    out: dict = {}
    for key, v in flat.items():
        cur = out
        parts = key.split(".")
        for p in parts[:-1]:
            cur = cur.setdefault(p, {})
        cur[parts[-1]] = v
    return out


def pick_profile(total_gb: float | None) -> str:
    if not total_gb:
        return "16"
    best = "6"
    for key, p in PROFILES.items():
        if total_gb + 1.0 >= p["vram"]:
            best = key
    return best


class Config:
    def __init__(self, path: Path | None = None, overrides: dict | None = None):
        self.path = Path(path) if path else home() / "config.json"
        self._lock = threading.Lock()
        self.user: dict = {}
        if self.path.exists():
            try:
                self.user = json.loads(self.path.read_text("utf-8"))
            except Exception:
                self.user = {}
        self.overrides = overrides or {}
        self._env = {}
        if os.environ.get("STUDIO_K2_ENGINE"):
            self._env["engine"] = os.environ["STUDIO_K2_ENGINE"]
        if os.environ.get("STUDIO_K2_DATA"):
            self._env["data_dir"] = os.environ["STUDIO_K2_DATA"]
        self.fast = os.environ.get("STUDIO_K2_FAST") == "1"
        self._rebuild()

    def _rebuild(self) -> None:
        self.data = _merge(_merge(_merge(DEFAULTS, self.user), self._env), self.overrides)

    def get(self, dotted: str, default=None):
        cur = self.data
        for p in dotted.split("."):
            if not isinstance(cur, dict) or p not in cur:
                return default
            cur = cur[p]
        return cur

    @property
    def data_dir(self) -> Path:
        p = Path(self.data["data_dir"])
        p = p if p.is_absolute() else home() / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def loras_dir(self) -> Path:
        v = self.data.get("loras_dir")
        p = Path(v) if v else self.data_dir / "loras"
        p = p if p.is_absolute() else home() / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    def update(self, patch: dict) -> list[str]:
        """Applique un patch plat {"model.id": "..."}; ignore les clés non modifiables. Retourne les clés appliquées."""
        applied = []
        with self._lock:
            flat = _flatten(self.user)
            for k, v in patch.items():
                if k in EDITABLE:
                    flat[k] = v
                    applied.append(k)
            self.user = _unflatten(flat)
            self._rebuild()
            try:
                self.path.write_text(json.dumps(self.user, indent=2, ensure_ascii=False), "utf-8")
            except OSError:
                pass
        return applied

    def public(self) -> dict:
        return {k: self.get(k) for k in sorted(EDITABLE)}
