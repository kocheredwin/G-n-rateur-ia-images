"""File d'attente de génération : un seul travail à la fois sur le GPU."""
from __future__ import annotations

import queue
import random
import threading
import time
import traceback
import uuid

from PIL import Image

from . import edit
from .config import PROFILES, Config
from .engines.base import Cancelled, EngineError, GenParams
from .lora.manager import LoraLibrary
from .store import Store


class JobError(Exception):
    pass


class Job:
    def __init__(self, kind: str, params: dict):
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.params = kind, params
        self.status = "queued"  # queued | running | done | error | cancelled
        self.progress = 0.0
        self.message = "En attente…"
        self.images: list[dict] = []
        self.error: str | None = None
        self.created = time.time()
        self.started = self.finished = None
        self.cancel = threading.Event()

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "progress": round(self.progress, 3), "message": self.message,
                "images": self.images, "error": self.error, "created": self.created, "started": self.started, "finished": self.finished,
                "prompt": self.params.get("prompt", ""), "mode": self.params.get("mode")}


class JobManager:
    def __init__(self, cfg: Config, store: Store, library: LoraLibrary, engine_getter, profile_getter, gpu_lock: threading.Lock):
        self.cfg, self.store, self.library = cfg, store, library
        self.engine_getter, self.profile_getter, self.gpu_lock = engine_getter, profile_getter, gpu_lock
        self.jobs: dict[str, Job] = {}
        self.q: queue.Queue[Job] = queue.Queue()
        self.last_duration: float | None = None
        self.current: Job | None = None
        threading.Thread(target=self._worker, daemon=True, name="jobs").start()

    # -- API publique -------------------------------------------------------------------------
    def submit(self, kind: str, params: dict) -> Job:
        job = Job(kind, params)
        self.jobs[job.id] = job
        if len(self.jobs) > 200:
            for k in [k for k, j in self.jobs.items() if j.status in ("done", "error", "cancelled")][:100]:
                self.jobs.pop(k, None)
        self.q.put(job)
        return job

    def get(self, jid: str) -> Job | None:
        return self.jobs.get(jid)

    def cancel(self, jid: str) -> bool:
        j = self.jobs.get(jid)
        if not j or j.status in ("done", "error", "cancelled"):
            return False
        j.cancel.set()
        if j.status == "queued":
            j.status, j.message, j.finished = "cancelled", "Annulé", time.time()
        return True

    def pending(self) -> int:
        return sum(1 for j in self.jobs.values() if j.status in ("queued", "running"))

    # -- exécution ----------------------------------------------------------------------------
    def _worker(self) -> None:
        while True:
            job = self.q.get()
            if job.status == "cancelled":
                continue
            self.current = job
            try:
                with self.gpu_lock:
                    if job.cancel.is_set():
                        raise Cancelled()
                    job.status, job.started, job.message = "running", time.time(), "Préparation…"
                    self._run(job)
                job.status, job.progress, job.message = "done", 1.0, "Terminé"
            except Cancelled:
                job.status, job.message = "cancelled", "Annulé"
            except (EngineError, JobError) as e:
                job.status, job.error, job.message = "error", str(e), str(e)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                job.status, job.error, job.message = "error", f"Erreur inattendue : {e}", "Erreur"
            finally:
                job.finished = time.time()
                self.current = None

    def _resolve_loras(self, specs: list, engine) -> list[dict]:
        out = []
        for s in specs or []:
            meta = self.library.get(s["name"])
            if not meta:
                raise JobError(f"LoRA introuvable : « {s['name']} ».")
            if meta.get("mock") and not engine.simulated:
                raise JobError(f"« {s['name']} » est une LoRA de démonstration : elle ne fonctionne pas avec le vrai moteur. Entraîne-la de nouveau.")
            base = meta.get("base")
            if base and base != self.cfg.get("model.key") and not meta.get("mock"):
                raise JobError(f"« {s['name']} » a été entraînée pour un autre modèle ({base}) : repasse sur ce modèle pour l'utiliser.")
            out.append({"name": meta["name"], "path": meta["path"], "weight": float(s.get("weight", 1.0)), "mock": meta.get("mock", False)})
        return out

    def _gen_defaults(self, mode: str) -> dict:
        g = self.cfg.get("generation.draft" if mode == "draft" else "generation.quality")
        return {"steps": int(g["steps"]), "guidance": float(g["guidance"]), "scale": float(g.get("scale", 1.0))}

    def _run(self, job: Job) -> None:
        p = job.params
        engine = self.engine_getter()
        prof = PROFILES[self.profile_getter()]
        mode = p.get("mode", "quality")
        d = self._gen_defaults(mode)
        steps = int(p.get("steps") or d["steps"])
        guidance = float(p.get("guidance") if p.get("guidance") is not None else d["guidance"])
        loras = self._resolve_loras(p.get("loras"), engine)
        job.message = "Chargement du modèle…" if not engine.simulated else "Génération…"
        engine.ensure_loaded()
        job.message = "Génération…"
        base_meta = {"mode": mode, "negative": p.get("negative", ""), "steps": steps, "guidance": guidance,
                     "model": self.cfg.get("model.label"), "loras": [{"name": l["name"], "weight": l["weight"]} for l in loras]}

        def progress_for(i: int, n: int):
            def cb(step: int, total: int):
                if job.cancel.is_set():
                    raise Cancelled()
                job.progress = (i + step / max(1, total)) / n
            return cb

        def save(img: Image.Image, extra: dict, t0: float) -> None:
            meta = {**base_meta, **extra, "duration": round(time.time() - t0, 2)}
            rec = self.store.add_image(img, meta)
            job.images.append(rec)
            self.last_duration = rec["duration"]

        kind = job.kind
        if kind == "generate":
            n = max(1, min(4, int(p.get("count", 1))))
            for i in range(n):
                t0 = job.created if i == 0 else time.time()
                seed = int(p["seed"]) if p.get("seed") is not None and i == 0 else random.randint(0, 2**31 - 1)
                w, h = edit.normalize_size(p.get("width", 1024), p.get("height", 1024), prof["max_side"])
                if mode == "draft":
                    s = d["scale"]
                    w, h = edit.normalize_size(int(w * s), int(h * s), prof["max_side"])
                gp = GenParams(prompt=p["prompt"], negative=p.get("negative", ""), width=w, height=h, steps=steps, guidance=guidance, seed=seed, loras=loras, draft=(mode == "draft"))
                img = engine.generate(gp, progress_for(i, n))
                save(img, {"kind": "generate", "prompt": p["prompt"], "seed": seed, "req_width": p["width"], "req_height": p["height"]}, t0)
        elif kind in ("inpaint", "outpaint"):
            src = self.store.get(p["image_id"])
            if not src:
                raise JobError("Image source introuvable.")
            orig = self.store.load_image(p["image_id"])
            if kind == "inpaint":
                mask = edit.decode_mask(p["mask"], orig.size)
                canvas, kind_label = orig, "inpaint"
            else:
                canvas, mask, _ = edit.prepare_outpaint(orig, p.get("left", 0), p.get("top", 0), p.get("right", 0), p.get("bottom", 0))
                kind_label = "outpaint"
            if not mask.getbbox():
                raise JobError("Peins d'abord la zone à retoucher." if kind == "inpaint" else "Choisis une zone à ajouter autour de l'image.")
            w, h = edit.normalize_size(canvas.width, canvas.height, prof["max_side"])
            seed = random.randint(0, 2**31 - 1)
            gp = GenParams(prompt=p.get("prompt") or src.get("prompt", ""), negative=p.get("negative", ""), width=w, height=h, steps=steps, guidance=guidance, seed=seed, loras=loras,
                           init_image=canvas.resize((w, h), Image.LANCZOS), mask=mask.resize((w, h), Image.LANCZOS), strength=float(p.get("strength", 0.95)), draft=False)
            gen = engine.generate(gp, progress_for(0, 1))
            result = edit.composite_keep_original(canvas, gen, mask)
            save(result, {"kind": kind_label, "prompt": gp.prompt, "seed": seed, "parent": p["image_id"]}, job.created)
        elif kind == "upscale":
            src = self.store.get(p["image_id"])
            if not src:
                raise JobError("Image source introuvable.")
            orig = self.store.load_image(p["image_id"])
            factor = 4 if int(p.get("factor", 2)) >= 4 else 2
            if max(orig.size) * factor > 8192:
                raise JobError("L'image serait trop grande (8192 px maximum).")
            up = edit.upscale(orig, factor)
            job.progress = 0.4
            if p.get("refine") and max(up.size) <= prof["max_side"]:
                w, h = edit.normalize_size(*up.size, prof["max_side"])
                gp = GenParams(prompt=src.get("prompt", ""), width=w, height=h, steps=steps, guidance=guidance, seed=int(src.get("seed") or 0), loras=loras, init_image=up.resize((w, h)), strength=0.25)
                up = engine.generate(gp, progress_for(0, 1)).resize(up.size, Image.LANCZOS)
            save(up, {"kind": "upscale", "prompt": src.get("prompt", ""), "seed": src.get("seed"), "parent": p["image_id"], "factor": factor}, job.created)
        else:
            raise JobError(f"Type de travail inconnu : {kind}")
