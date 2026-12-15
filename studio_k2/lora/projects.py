"""Projets d'entraînement : un dossier par projet (images + légendes + réglages + état d'entraînement)."""
from __future__ import annotations

import io
import json
import shutil
import threading
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from .manager import KINDS, slug


class ProjectStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    # -- persistance --------------------------------------------------------------------------
    def dir(self, pid: str) -> Path:
        return self.root / pid

    def _file(self, pid: str) -> Path:
        return self.dir(pid) / "project.json"

    def get(self, pid: str) -> dict | None:
        f = self._file(pid)
        if not f.exists():
            return None
        return json.loads(f.read_text("utf-8"))

    def save(self, proj: dict) -> None:
        with self._lock:
            tmp = self._file(proj["id"]).with_suffix(".tmp")
            tmp.write_text(json.dumps(proj, ensure_ascii=False, indent=1), "utf-8")
            tmp.replace(self._file(proj["id"]))

    def list(self) -> list[dict]:
        out = [self.get(p.name) for p in self.root.iterdir() if p.is_dir()]
        return sorted([p for p in out if p], key=lambda p: -p["created"])

    # -- cycle de vie -------------------------------------------------------------------------
    def create(self, name: str, kind: str, trigger: str = "") -> dict:
        if kind not in KINDS:
            raise ValueError("Type de LoRA inconnu.")
        name = slug(name, "ma-lora")
        pid = f"{name}-{uuid.uuid4().hex[:6]}"
        (self.dir(pid) / "images").mkdir(parents=True)
        proj = {"id": pid, "name": name, "kind": kind, "trigger": slug(trigger or name, name), "created": time.time(),
                "step": 0, "images": [], "settings": {}, "train": {"status": "idle", "step": 0, "total": 0, "loss": [], "samples": [], "message": "", "lora": None}}
        self.save(proj)
        return proj

    def update(self, pid: str, **fields) -> dict:
        proj = self.get(pid)
        if not proj:
            raise KeyError(pid)
        for k in ("name", "kind", "trigger", "step", "settings"):
            if k in fields and fields[k] is not None:
                if k == "kind" and fields[k] not in KINDS:
                    raise ValueError("Type de LoRA inconnu.")
                proj[k] = slug(fields[k], proj[k]) if k in ("name", "trigger") else fields[k]
        self.save(proj)
        return proj

    def delete(self, pid: str) -> bool:
        d = self.dir(pid)
        if not d.exists():
            return False
        shutil.rmtree(d, ignore_errors=True)
        return True

    # -- images -------------------------------------------------------------------------------
    def add_image(self, pid: str, filename: str, data: bytes) -> dict:
        proj = self.get(pid)
        if not proj:
            raise KeyError(pid)
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"« {filename} » n'est pas une image lisible.") from e
        im = ImageOps.exif_transpose(im)
        n = max([int(i["file"][4:9]) for i in proj["images"]] + [0]) + 1
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            ext = "png"
        else:
            im = im.convert("RGB")
            ext = "jpg"
        fname = f"img_{n:05d}.{ext}"
        im.save(self.dir(pid) / "images" / fname, quality=95) if ext == "jpg" else im.save(self.dir(pid) / "images" / fname)
        rec = {"file": fname, "caption": "", "width": im.width, "height": im.height, "orig": filename, "small": min(im.size) < 512}
        proj["images"].append(rec)
        self.save(proj)
        return rec

    def remove_image(self, pid: str, fname: str) -> bool:
        proj = self.get(pid)
        if not proj:
            return False
        before = len(proj["images"])
        proj["images"] = [i for i in proj["images"] if i["file"] != fname]
        (self.dir(pid) / "images" / fname).unlink(missing_ok=True)
        self.save(proj)
        return len(proj["images"]) < before

    def set_caption(self, pid: str, fname: str, text: str) -> bool:
        proj = self.get(pid)
        if not proj:
            return False
        for i in proj["images"]:
            if i["file"] == fname:
                i["caption"] = text.strip()
                self.save(proj)
                return True
        return False

    def image_path(self, pid: str, fname: str) -> Path:
        return self.dir(pid) / "images" / Path(fname).name

    # -- export vers un dossier d'entraînement (format kohya / ai-toolkit : image + .txt) -----
    def export_dataset(self, pid: str) -> Path:
        proj = self.get(pid)
        if not proj:
            raise KeyError(pid)
        out = self.dir(pid) / "dataset"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        trig = proj["trigger"]
        for i in proj["images"]:
            shutil.copy2(self.image_path(pid, i["file"]), out / i["file"])
            cap = i["caption"].strip()
            text = f"{trig}, {cap}" if cap and not cap.lower().startswith(trig.lower()) else (cap or trig)
            (out / (Path(i["file"]).stem + ".txt")).write_text(text, "utf-8")
        return out

    def set_train(self, pid: str, **fields) -> None:
        with self._lock:
            proj = self.get(pid)
            if proj:
                proj["train"].update(fields)
                self.save(proj)
