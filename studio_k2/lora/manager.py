"""LoRA installées : fichiers .safetensors + fiche .json (nom, mot déclencheur, type…)."""
from __future__ import annotations

import json
import re
import struct
import time
from pathlib import Path

KINDS = ("character", "object", "style", "concept")


def slug(name: str, default: str = "lora") -> str:
    s = re.sub(r"[^a-z0-9_-]+", "-", (name or "").lower()).strip("-")
    return s or default


def write_dummy_safetensors(path: Path, metadata: dict) -> None:
    """Fichier .safetensors minimal et valide (un seul tenseur factice). Réservé au mode démo."""
    header = {"__metadata__": {k: str(v) for k, v in metadata.items()}, "dummy": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}
    hb = json.dumps(header).encode()
    hb += b" " * ((8 - len(hb) % 8) % 8)
    path.write_bytes(struct.pack("<Q", len(hb)) + hb + b"\x00\x00\x00\x00")


class LoraLibrary:
    def __init__(self, loras_dir: Path):
        self.dir = Path(loras_dir)
        self.dir.mkdir(parents=True, exist_ok=True)

    def _meta_path(self, name: str) -> Path:
        return self.dir / f"{name}.json"

    def get(self, name: str) -> dict | None:
        f = self.dir / f"{name}.safetensors"
        if not f.exists():
            return None
        meta = {"name": name, "trigger": name, "kind": "concept", "mock": False}
        mp = self._meta_path(name)
        if mp.exists():
            try:
                meta.update(json.loads(mp.read_text("utf-8")))
            except Exception:
                pass
        meta["name"] = name
        meta["path"] = str(f)
        meta["size_mb"] = round(f.stat().st_size / 1e6, 2)
        return meta

    def list(self) -> list[dict]:
        out = [self.get(p.stem) for p in sorted(self.dir.glob("*.safetensors"))]
        return [m for m in out if m]

    def install(self, name: str, src: Path | None, meta: dict, mock: bool = False) -> dict:
        name = slug(name)
        dest = self.dir / f"{name}.safetensors"
        if mock:
            write_dummy_safetensors(dest, {"studio_k2": "demo", **{k: v for k, v in meta.items() if isinstance(v, (str, int, float))}})
        elif src:
            dest.write_bytes(Path(src).read_bytes())
        meta = {**meta, "name": name, "mock": mock, "created": time.time()}
        self._meta_path(name).write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
        return self.get(name)  # type: ignore[return-value]

    def update(self, name: str, **fields) -> dict | None:
        cur = self.get(name)
        if not cur:
            return None
        keep = {k: v for k, v in cur.items() if k not in ("path", "size_mb")}
        keep.update({k: v for k, v in fields.items() if k in ("trigger", "kind")})
        self._meta_path(name).write_text(json.dumps(keep, ensure_ascii=False, indent=2), "utf-8")
        return self.get(name)

    def delete(self, name: str) -> bool:
        f = self.dir / f"{name}.safetensors"
        existed = f.exists()
        f.unlink(missing_ok=True)
        self._meta_path(name).unlink(missing_ok=True)
        return existed
