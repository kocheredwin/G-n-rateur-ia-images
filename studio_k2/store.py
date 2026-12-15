"""Galerie : images PNG + miniatures + index SQLite."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from PIL import Image
from PIL.PngImagePlugin import PngInfo


class Store:
    def __init__(self, data_dir: Path):
        self.images_dir = data_dir / "images"
        self.thumbs_dir = data_dir / "thumbs"
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(str(data_dir / "gallery.db"), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS images (id TEXT PRIMARY KEY, created REAL, kind TEXT, mode TEXT,"
            " prompt TEXT, favorite INTEGER DEFAULT 0, meta TEXT)"
        )
        self.db.commit()

    def add_image(self, img: Image.Image, meta: dict) -> dict:
        iid = uuid.uuid4().hex[:12]
        meta = dict(meta)
        meta.update({"id": iid, "width": img.width, "height": img.height})
        created = time.time()
        info = PngInfo()
        info.add_text("studio_k2", json.dumps(meta, ensure_ascii=False))
        img.convert("RGB").save(self.images_dir / f"{iid}.png", pnginfo=info)
        th = img.convert("RGB")
        th.thumbnail((384, 384))
        th.save(self.thumbs_dir / f"{iid}.jpg", quality=88)
        with self._lock:
            self.db.execute(
                "INSERT INTO images (id, created, kind, mode, prompt, favorite, meta) VALUES (?,?,?,?,?,0,?)",
                (iid, created, meta.get("kind", "generate"), meta.get("mode", "quality"), meta.get("prompt", ""), json.dumps(meta, ensure_ascii=False)),
            )
            self.db.commit()
        return self.get(iid)  # type: ignore[return-value]

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        d = json.loads(r["meta"])
        d.update({"id": r["id"], "created": r["created"], "favorite": bool(r["favorite"])})
        return d

    def get(self, iid: str) -> dict | None:
        with self._lock:
            r = self.db.execute("SELECT * FROM images WHERE id=?", (iid,)).fetchone()
        return self._row(r) if r else None

    def list(self, limit: int = 60, offset: int = 0, q: str = "", favorite: bool = False) -> dict:
        where, args = [], []
        if q:
            where.append("prompt LIKE ?")
            args.append(f"%{q}%")
        if favorite:
            where.append("favorite=1")
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        with self._lock:
            total = self.db.execute(f"SELECT COUNT(*) c FROM images {clause}", args).fetchone()["c"]
            rows = self.db.execute(
                f"SELECT * FROM images {clause} ORDER BY created DESC LIMIT ? OFFSET ?", [*args, limit, offset]
            ).fetchall()
        return {"total": total, "items": [self._row(r) for r in rows]}

    def set_favorite(self, iid: str, value: bool) -> bool:
        with self._lock:
            cur = self.db.execute("UPDATE images SET favorite=? WHERE id=?", (1 if value else 0, iid))
            self.db.commit()
        return cur.rowcount > 0

    def delete(self, iid: str) -> bool:
        with self._lock:
            cur = self.db.execute("DELETE FROM images WHERE id=?", (iid,))
            self.db.commit()
        for p in (self.images_dir / f"{iid}.png", self.thumbs_dir / f"{iid}.jpg"):
            p.unlink(missing_ok=True)
        return cur.rowcount > 0

    def path(self, iid: str) -> Path:
        return self.images_dir / f"{iid}.png"

    def thumb_path(self, iid: str) -> Path:
        return self.thumbs_dir / f"{iid}.jpg"

    def load_image(self, iid: str) -> Image.Image:
        img = Image.open(self.path(iid))
        img.load()
        return img.convert("RGB")
