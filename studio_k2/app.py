"""API locale de Studio K2 (FastAPI) + service de l'interface."""
from __future__ import annotations

import io
import threading
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from . import __version__, edit, gpu
from .config import MODELS, PROFILES, Config, model_patch, pick_profile
from .engines.base import Engine
from .engines.mock import MockEngine
from .jobs import JobManager
from .lora.captioner import caption_image
from .lora.manager import KINDS, LoraLibrary
from .lora.presets import estimate_minutes, preset
from .lora.projects import ProjectStore
from .lora.trainer import TrainerManager, TrainError, effective_settings
from .store import Store

WEB_DIR = Path(__file__).resolve().parent / "web"
RATIOS = {"1:1": (1, 1), "16:9": (16, 9), "4:3": (4, 3), "3:4": (3, 4), "9:16": (9, 16)}


class LoraSel(BaseModel):
    name: str
    weight: float = Field(1.0, ge=0, le=2)


class GenerateReq(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    negative: str = ""
    mode: str = Field("quality", pattern="^(draft|quality)$")
    ratio: str = "1:1"
    width: int | None = None
    height: int | None = None
    count: int = Field(1, ge=1, le=4)
    seed: int | None = None
    steps: int | None = Field(None, ge=1, le=100)
    guidance: float | None = Field(None, ge=0, le=20)
    loras: list[LoraSel] = []


class InpaintReq(BaseModel):
    image_id: str
    mask: str
    prompt: str = ""
    strength: float = Field(0.95, ge=0.1, le=1.0)
    loras: list[LoraSel] = []


class OutpaintReq(BaseModel):
    image_id: str
    left: int = Field(0, ge=0, le=4096)
    top: int = Field(0, ge=0, le=4096)
    right: int = Field(0, ge=0, le=4096)
    bottom: int = Field(0, ge=0, le=4096)
    prompt: str = ""
    loras: list[LoraSel] = []


class UpscaleReq(BaseModel):
    image_id: str
    factor: int = Field(2, ge=2, le=4)
    refine: bool = False


class ProjectReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    kind: str
    trigger: str = ""


class ProjectPatch(BaseModel):
    name: str | None = None
    kind: str | None = None
    trigger: str | None = None
    step: int | None = None
    settings: dict | None = None


class CaptionReq(BaseModel):
    caption: str = ""


class Runtime:
    """Contient le moteur courant et sait le recréer quand les réglages changent."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.engine: Engine | None = None
        self.lock = threading.Lock()

    def profile_key(self) -> str:
        p = self.cfg.get("profile", "auto")
        if p in PROFILES:
            return p
        info = gpu.vram_info()
        return pick_profile(info["total"] if info else None)

    def _wanted(self) -> str:
        e = self.cfg.get("engine", "auto")
        if e in ("mock", "diffusers"):
            return e
        if not (self.cfg.get("model.path") or self.cfg.get("model.id")):
            return "mock"
        try:
            import diffusers  # noqa: F401
            import torch

            return "diffusers" if torch.cuda.is_available() else "mock"
        except Exception:  # noqa: BLE001
            return "mock"

    def get(self) -> Engine:
        with self.lock:
            want = self._wanted()
            if self.engine is None or self.engine.name != want:
                if self.engine is not None:
                    self.engine.unload()
                if want == "diffusers":
                    from .engines.diffusers_engine import DiffusersEngine

                    self.engine = DiffusersEngine(self.cfg, self.profile_key)
                else:
                    self.engine = MockEngine(fast=self.cfg.fast)
            return self.engine

    def reset(self) -> None:
        with self.lock:
            if self.engine is not None:
                self.engine.unload()
            self.engine = None


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config()
    app = FastAPI(title="Studio K2", version=__version__)
    store = Store(cfg.data_dir)
    library = LoraLibrary(cfg.loras_dir)
    projects = ProjectStore(cfg.data_dir / "lora_projects")
    rt = Runtime(cfg)
    gpu_lock = threading.Lock()
    jobs = JobManager(cfg, store, library, rt.get, rt.profile_key, gpu_lock)
    trainer = TrainerManager(cfg, projects, library, gpu_lock, rt.get, lambda: rt.get().simulated)
    app.state.cfg, app.state.store, app.state.jobs, app.state.rt = cfg, store, jobs, rt

    def need_image(iid: str) -> dict:
        rec = store.get(iid)
        if not rec:
            raise HTTPException(404, "Image introuvable.")
        return rec

    def need_project(pid: str) -> dict:
        p = projects.get(pid)
        if not p:
            raise HTTPException(404, "Projet introuvable.")
        return p

    # ---------------------------------------------------------------- état & réglages
    @app.get("/api/status")
    def status():
        eng = rt.get()
        es = eng.status()
        training = trainer.running()
        state = "training" if training else ("busy" if jobs.current else es["state"])
        if state == "idle":
            state = "ready"
        return {"state": state, "engine": eng.name, "simulated": eng.simulated, "error": es["error"], "model": cfg.get("model.label"), "params": cfg.get("model.params"),
                "profile": rt.profile_key(), "profile_label": PROFILES[rt.profile_key()]["label"], "vram": gpu.vram_info(), "last_duration": jobs.last_duration,
                "queue": jobs.pending(), "training": training, "local": True, "version": __version__}

    @app.get("/api/settings")
    def get_settings():
        info = gpu.vram_info()
        return {"values": cfg.public(), "profiles": [{"key": k, "label": v["label"]} for k, v in PROFILES.items()],
                "detected_profile": pick_profile(info["total"] if info else None) if info else None, "gpu": info}

    @app.put("/api/settings")
    def put_settings(patch: dict):
        applied = cfg.update(patch)
        if any(k.startswith(("model.", "engine", "profile")) for k in applied):
            rt.reset()
        return {"applied": applied, "values": cfg.public()}

    @app.get("/api/models")
    def list_models():
        active = cfg.get("model.key")
        return [{"key": k, "label": m["label"], "params": m["params"], "hint": m["hint"], "active": k == active} for k, m in MODELS.items()]

    @app.post("/api/model")
    def switch_model(body: dict):
        key = body.get("key")
        if key not in MODELS:
            raise HTTPException(400, "Modèle inconnu.")
        if jobs.current or trainer.running():
            raise HTTPException(409, "Attends la fin de la génération ou de l'entraînement en cours.")
        cfg.update(model_patch(key))
        rt.reset()
        return {"active": key, "label": MODELS[key]["label"]}

    # ---------------------------------------------------------------- génération
    def lora_dicts(items):
        return [i.model_dump() for i in items]

    @app.post("/api/generate")
    def generate(req: GenerateReq):
        w, h = req.width, req.height
        if not (w and h):
            a, b = RATIOS.get(req.ratio, (1, 1))
            long = int(cfg.get("model.long_side") or 1024)
            w, h = (long, round(long * b / a)) if a >= b else (round(long * a / b), long)
        job = jobs.submit("generate", {**req.model_dump(exclude={"loras"}), "width": w, "height": h, "loras": lora_dicts(req.loras)})
        return job.public()

    @app.post("/api/edit/inpaint")
    def inpaint(req: InpaintReq):
        need_image(req.image_id)
        return jobs.submit("inpaint", {**req.model_dump(exclude={"loras"}), "mode": "quality", "loras": lora_dicts(req.loras)}).public()

    @app.post("/api/edit/outpaint")
    def outpaint(req: OutpaintReq):
        need_image(req.image_id)
        if not (req.left or req.top or req.right or req.bottom):
            raise HTTPException(400, "Choisis une zone à ajouter autour de l'image.")
        return jobs.submit("outpaint", {**req.model_dump(exclude={"loras"}), "mode": "quality", "loras": lora_dicts(req.loras)}).public()

    @app.post("/api/edit/upscale")
    def upscale(req: UpscaleReq):
        need_image(req.image_id)
        return jobs.submit("upscale", {**req.model_dump(), "mode": "quality"}).public()

    @app.get("/api/jobs/{jid}")
    def get_job(jid: str):
        j = jobs.get(jid)
        if not j:
            raise HTTPException(404, "Travail introuvable.")
        return j.public()

    @app.post("/api/jobs/{jid}/cancel")
    def cancel_job(jid: str):
        return {"cancelled": jobs.cancel(jid)}

    # ---------------------------------------------------------------- galerie
    @app.get("/api/gallery")
    def gallery(limit: int = 60, offset: int = 0, q: str = "", favorite: bool = False):
        return store.list(min(max(limit, 1), 200), max(offset, 0), q, favorite)

    @app.post("/api/images/upload")
    async def upload_image(file: UploadFile = File(...)):
        data = await file.read()
        try:
            img = Image.open(io.BytesIO(data))
            img.load()
        except Exception:  # noqa: BLE001
            raise HTTPException(400, "Ce fichier n'est pas une image lisible.")
        img = edit.exif_fix(img).convert("RGB")
        if max(img.size) > 4096:
            img.thumbnail((4096, 4096))
        return store.add_image(img, {"kind": "upload", "prompt": Path(file.filename or "image").stem, "mode": "quality"})

    @app.get("/api/images/{iid}")
    def image_meta(iid: str):
        return need_image(iid)

    @app.get("/api/images/{iid}/file")
    def image_file(iid: str, download: bool = False):
        need_image(iid)
        return FileResponse(store.path(iid), media_type="image/png", filename=f"studio-k2-{iid}.png" if download else None)

    @app.get("/api/images/{iid}/thumb")
    def image_thumb(iid: str):
        need_image(iid)
        return FileResponse(store.thumb_path(iid), media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})

    @app.post("/api/images/{iid}/favorite")
    def favorite(iid: str, value: bool = True):
        need_image(iid)
        store.set_favorite(iid, value)
        return store.get(iid)

    @app.delete("/api/images/{iid}")
    def delete_image(iid: str):
        need_image(iid)
        store.delete(iid)
        return {"deleted": True}

    # ---------------------------------------------------------------- LoRA installées
    @app.get("/api/loras")
    def list_loras():
        cur = cfg.get("model.key")
        return [{**{k: v for k, v in m.items() if k != "path"}, "compatible": (not m.get("base")) or m.get("base") == cur or bool(m.get("mock"))} for m in library.list()]

    @app.patch("/api/loras/{name}")
    def patch_lora(name: str, body: dict):
        m = library.update(name, **{k: body[k] for k in ("trigger", "kind") if k in body})
        if not m:
            raise HTTPException(404, "LoRA introuvable.")
        return {k: v for k, v in m.items() if k != "path"}

    @app.delete("/api/loras/{name}")
    def delete_lora(name: str):
        if not library.delete(name):
            raise HTTPException(404, "LoRA introuvable.")
        return {"deleted": True}

    # ---------------------------------------------------------------- atelier LoRA
    @app.get("/api/lora/preset")
    def lora_preset(kind: str):
        if kind not in KINDS:
            raise HTTPException(400, "Type inconnu.")
        return preset(kind, rt.profile_key())

    @app.post("/api/lora/estimate")
    def lora_estimate(settings: dict):
        return {"est_minutes": estimate_minutes(settings, rt.profile_key())}

    @app.get("/api/lora/projects")
    def list_projects():
        return projects.list()

    @app.post("/api/lora/projects")
    def create_project(req: ProjectReq):
        try:
            p = projects.create(req.name, req.kind, req.trigger)
        except ValueError as e:
            raise HTTPException(400, str(e))
        projects.update(p["id"], settings=preset(req.kind, rt.profile_key()))
        return projects.get(p["id"])

    @app.get("/api/lora/projects/{pid}")
    def get_project(pid: str):
        return need_project(pid)

    @app.patch("/api/lora/projects/{pid}")
    def patch_project(pid: str, body: ProjectPatch):
        need_project(pid)
        try:
            return projects.update(pid, **body.model_dump())
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.delete("/api/lora/projects/{pid}")
    def delete_project(pid: str):
        if trainer.running() == pid:
            raise HTTPException(409, "Arrête d'abord l'entraînement.")
        need_project(pid)
        projects.delete(pid)
        return {"deleted": True}

    @app.post("/api/lora/projects/{pid}/images")
    async def add_project_images(pid: str, files: list[UploadFile] = File(...)):
        need_project(pid)
        added, errors = [], []
        for f in files:
            try:
                added.append(projects.add_image(pid, f.filename or "image", await f.read()))
            except ValueError as e:
                errors.append(str(e))
        return {"added": added, "errors": errors, "project": projects.get(pid)}

    @app.get("/api/lora/projects/{pid}/images/{fname}")
    def project_image(pid: str, fname: str):
        need_project(pid)
        f = projects.image_path(pid, fname)
        if not f.exists():
            raise HTTPException(404, "Image introuvable.")
        return FileResponse(f, headers={"Cache-Control": "max-age=3600"})

    @app.delete("/api/lora/projects/{pid}/images/{fname}")
    def delete_project_image(pid: str, fname: str):
        need_project(pid)
        projects.remove_image(pid, fname)
        return projects.get(pid)

    @app.put("/api/lora/projects/{pid}/images/{fname}/caption")
    def set_caption(pid: str, fname: str, body: CaptionReq):
        need_project(pid)
        if not projects.set_caption(pid, fname, body.caption):
            raise HTTPException(404, "Image introuvable.")
        return {"ok": True}

    @app.post("/api/lora/projects/{pid}/autocaption")
    def autocaption(pid: str, only_empty: bool = True):
        proj = need_project(pid)
        n = 0
        for i in proj["images"]:
            if only_empty and i["caption"]:
                continue
            projects.set_caption(pid, i["file"], caption_image(str(projects.image_path(pid, i["file"])), cfg.get("captioner.model", "")))
            n += 1
        return {"captioned": n, "project": projects.get(pid), "note": "" if cfg.get("captioner.model") else "Légendes simples : aucun modèle de vision configuré. Relis-les et complète-les."}

    @app.post("/api/lora/projects/{pid}/train")
    def train(pid: str):
        need_project(pid)
        try:
            return trainer.start(pid)
        except TrainError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/lora/projects/{pid}/train/cancel")
    def train_cancel(pid: str):
        need_project(pid)
        trainer.cancel(pid)
        return {"ok": True}

    @app.get("/api/lora/projects/{pid}/train")
    def train_state(pid: str):
        return {**need_project(pid)["train"], "kind": trainer.kind(), "effective": effective_settings(need_project(pid))}

    @app.get("/api/lora/projects/{pid}/samples/{fname}")
    def sample(pid: str, fname: str):
        need_project(pid)
        base = projects.dir(pid)
        for d in (base / "samples", base / "out" / "samples", base / "out" / need_project(pid)["name"] / "samples"):
            f = d / Path(fname).name
            if f.exists():
                return FileResponse(f)
        raise HTTPException(404, "Aperçu introuvable.")

    @app.exception_handler(Exception)
    async def boom(_, exc: Exception):
        return JSONResponse({"detail": f"Erreur : {exc}"}, status_code=500)

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
    return app
