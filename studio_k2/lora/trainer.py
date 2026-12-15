"""Entraînement de LoRA.

Trois « moteurs » :
- mock        : simulation (démo, sans GPU) ; produit une LoRA factice marquée « démo ».
- ai-toolkit  : pilote ostris/ai-toolkit (à installer séparément, chemin dans les réglages).
- command     : commande personnalisée (kohya, diffusers…), avec des jetons {dataset} {output_dir}…

⚠️ Les deux derniers n'ont pas pu être exécutés ici (pas de GPU) : voir README.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..config import Config
from ..engines.mock import render
from .manager import LoraLibrary
from .presets import LR_FACTOR
from .projects import ProjectStore

PROGRESS_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*\[.*?\]")
LOSS_RE = re.compile(r"loss:\s*([0-9.]+(?:e[-+]?\d+)?)", re.I)


class TrainError(Exception):
    pass


@dataclass
class TrainCtx:
    project: dict
    dataset: Path
    out_dir: Path
    settings: dict
    cfg: Config
    update: Callable[..., None]
    cancelled: Callable[[], bool]
    fast: bool = False
    result: Path | None = None
    samples: list = field(default_factory=list)


def effective_settings(project: dict) -> dict:
    s = dict(project.get("settings") or {})
    s.setdefault("steps", 1500)
    s.setdefault("rank", 16)
    s.setdefault("resolution", 768)
    s.setdefault("lr", 1e-4)
    s.setdefault("batch", 1)
    s.setdefault("speed", "normal")
    s.setdefault("sample_prompt", "{trigger}")
    s["lr_effective"] = float(s["lr"]) * LR_FACTOR.get(s["speed"], 1.0)
    s["sample_prompt"] = s["sample_prompt"].replace("{trigger}", project["trigger"])
    return s


# -- simulation ----------------------------------------------------------------------------------
def run_mock(ctx: TrainCtx) -> None:
    total = int(ctx.settings["steps"])
    ticks = 100
    delay = 0.002 if ctx.fast else 0.12
    rnd = random.Random(7)
    ctx.samples_dir = ctx.out_dir / "samples"  # type: ignore[attr-defined]
    ctx.samples_dir.mkdir(parents=True, exist_ok=True)  # type: ignore[attr-defined]
    loss: list = []
    for t in range(1, ticks + 1):
        if ctx.cancelled():
            raise TrainError("cancelled")
        time.sleep(delay)
        step = round(total * t / ticks)
        loss.append([step, round(0.95 * math.exp(-3.2 * t / ticks) + 0.08 + (rnd.random() - 0.5) * 0.04, 4)])
        if t % 25 == 0:
            name = f"sample_{step:05d}.jpg"
            render(ctx.settings["sample_prompt"], t, 384, 384, label="DEMO").save(ctx.samples_dir / name)  # type: ignore[attr-defined]
            ctx.samples.append(name)
        ctx.update(step=step, total=total, loss=loss[-300:], samples=list(ctx.samples), message="Simulation (mode démo)")
    ctx.result = None  # LoRA factice écrite par le gestionnaire


# -- ai-toolkit / commande -----------------------------------------------------------------------
def build_ai_toolkit_config(ctx: TrainCtx) -> dict:
    p, s, cfg = ctx.project, ctx.settings, ctx.cfg
    model_src = cfg.get("trainer.model_path") or cfg.get("model.train_id") or cfg.get("model.path") or cfg.get("model.id")
    sdxl = cfg.get("model.key") == "sdxl-fast"
    model = {"name_or_path": model_src, "quantize": not sdxl}
    if cfg.get("trainer.arch"):
        model["arch"] = cfg.get("trainer.arch")
    process = {
        "type": "sd_trainer",
        "training_folder": str(ctx.out_dir),
        "device": "cuda:0",
        "trigger_word": p["trigger"],
        "network": {"type": "lora", "linear": int(s["rank"]), "linear_alpha": int(s["rank"])},
        "save": {"dtype": "float16", "save_every": max(100, int(s["steps"]) // 4), "max_step_saves_to_keep": 2},
        "datasets": [{"folder_path": str(ctx.dataset), "caption_ext": "txt", "caption_dropout_rate": 0.05, "cache_latents_to_disk": True, "resolution": [int(s["resolution"])]}],
        "train": {"batch_size": int(s["batch"]), "steps": int(s["steps"]), "gradient_accumulation_steps": 1, "train_unet": True, "train_text_encoder": False,
                  "gradient_checkpointing": True, "noise_scheduler": "ddpm" if sdxl else "flowmatch", "optimizer": "adamw8bit", "lr": s["lr_effective"], "dtype": "fp16" if sdxl else "bf16"},
        "model": model,
        "sample": {"sampler": "ddpm" if sdxl else "flowmatch", "sample_every": max(100, int(s["steps"]) // 5), "width": 768, "height": 768, "prompts": [s["sample_prompt"]], "seed": 42, "guidance_scale": 3.5, "sample_steps": 20},
    }
    extra = cfg.get("trainer.extra") or {}
    if isinstance(extra, dict):
        from ..config import _merge  # fusion profonde avec les réglages avancés de l'utilisateur
        process = _merge(process, extra)
    return {"job": "extension", "config": {"name": p["name"], "process": [process]}, "meta": {"name": p["name"], "version": "1.0"}}


def _run_subprocess(ctx: TrainCtx, cmd: list[str], cwd: str | None, expected: Path, sample_dir: Path | None) -> None:
    ctx.update(message="Démarrage de l'entraînement…")
    try:
        env = {**os.environ, **({"HF_TOKEN": ctx.cfg.get("hf.token")} if ctx.cfg.get("hf.token") else {})}
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env)
    except OSError as e:
        raise TrainError(f"Impossible de lancer l'entraînement : {e}") from e
    loss: list = []
    tail: list[str] = []
    total = int(ctx.settings["steps"])
    for line in proc.stdout or []:
        tail = (tail + [line.rstrip()])[-12:]
        if ctx.cancelled():
            proc.terminate()
            raise TrainError("cancelled")
        m = PROGRESS_RE.search(line)
        if m:
            step, total = int(m.group(1)), int(m.group(2))
            lm = LOSS_RE.search(line)
            if lm:
                loss.append([step, float(lm.group(1))])
            ctx.update(step=step, total=total, loss=loss[-300:], message="Entraînement en cours")
        if sample_dir and sample_dir.exists():
            ctx.update(samples=sorted(p.name for p in sample_dir.glob("*.jpg"))[-6:])
    code = proc.wait()
    if code != 0 or not expected.exists():
        raise TrainError("L'entraînement s'est arrêté avec une erreur.\n" + "\n".join(tail[-6:]))
    ctx.result = expected


def run_ai_toolkit(ctx: TrainCtx) -> None:
    root = ctx.cfg.get("trainer.ai_toolkit_path")
    if not root or not (Path(root) / "run.py").exists():
        raise TrainError("ai-toolkit introuvable : indique son dossier (celui qui contient run.py) dans les réglages, onglet Entraînement.")
    conf = build_ai_toolkit_config(ctx)
    cfg_file = ctx.out_dir / "config.yaml"
    cfg_file.write_text(json.dumps(conf, indent=2), "utf-8")  # JSON est du YAML valide
    name = ctx.project["name"]
    _run_subprocess(ctx, [sys.executable, "run.py", str(cfg_file)], root, ctx.out_dir / name / f"{name}.safetensors", ctx.out_dir / name / "samples")


def run_command(ctx: TrainCtx) -> None:
    tpl = ctx.cfg.get("trainer.command")
    if not tpl:
        raise TrainError("Aucune commande d'entraînement configurée (réglages, onglet Entraînement).")
    s, p = ctx.settings, ctx.project
    cmd = tpl.format(dataset=ctx.dataset, output_dir=ctx.out_dir, name=p["name"], trigger=p["trigger"], steps=s["steps"], rank=s["rank"],
                     lr=s["lr_effective"], resolution=s["resolution"], batch=s["batch"], model=ctx.cfg.get("trainer.model_path") or ctx.cfg.get("model.path") or ctx.cfg.get("model.id"))
    _run_subprocess(ctx, shlex.split(cmd, posix=(sys.platform != "win32")), None, ctx.out_dir / f"{p['name']}.safetensors", None)


class TrainerManager:
    def __init__(self, cfg: Config, projects: ProjectStore, library: LoraLibrary, gpu_lock: threading.Lock, engine_getter, simulated_getter):
        self.cfg, self.projects, self.library, self.gpu_lock = cfg, projects, library, gpu_lock
        self.engine_getter, self.simulated = engine_getter, simulated_getter
        self._cancel: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}

    def running(self) -> str | None:
        for pid, t in self._threads.items():
            if t.is_alive():
                return pid
        return None

    def kind(self) -> str:
        k = self.cfg.get("trainer.kind", "auto")
        if k == "auto":
            if self.simulated():
                return "mock"
            return "ai-toolkit" if self.cfg.get("trainer.ai_toolkit_path") else ("command" if self.cfg.get("trainer.command") else "ai-toolkit")
        return k

    def start(self, pid: str) -> dict:
        proj = self.projects.get(pid)
        if not proj:
            raise KeyError(pid)
        if self.running():
            raise TrainError("Un entraînement est déjà en cours.")
        if not proj["images"]:
            raise TrainError("Ajoute au moins une image avant d'entraîner.")
        ev = threading.Event()
        self._cancel[pid] = ev
        total = int(effective_settings(proj)["steps"])
        self.projects.set_train(pid, status="queued", step=0, total=total, loss=[], samples=[], message="En attente du GPU…", lora=None, started=time.time())
        t = threading.Thread(target=self._run, args=(pid, ev), daemon=True, name=f"train-{pid}")
        self._threads[pid] = t
        t.start()
        return self.projects.get(pid)["train"]

    def cancel(self, pid: str) -> None:
        if pid in self._cancel:
            self._cancel[pid].set()

    def _run(self, pid: str, ev: threading.Event) -> None:
        kind = self.kind()
        with self.gpu_lock:
            try:
                proj = self.projects.get(pid)
                if proj is None:
                    return
                settings = effective_settings(proj)
                dataset = self.projects.export_dataset(pid)
                out_dir = self.projects.dir(pid) / "out"
                out_dir.mkdir(exist_ok=True)
                eng = self.engine_getter()
                if not eng.simulated:
                    eng.unload()  # libère la VRAM pour l'entraînement
                self.projects.set_train(pid, status="running", message="Entraînement en cours", total=int(settings["steps"]))
                ctx = TrainCtx(proj, dataset, out_dir, settings, self.cfg, lambda **f: self.projects.set_train(pid, **f), ev.is_set, fast=self.cfg.fast)
                {"mock": run_mock, "ai-toolkit": run_ai_toolkit, "command": run_command}[kind](ctx)
                meta = {"trigger": proj["trigger"], "kind": proj["kind"], "project": pid, "base": self.cfg.get("model.key"), "steps": settings["steps"], "rank": settings["rank"]}
                lora = self.library.install(proj["name"], ctx.result, meta, mock=(kind == "mock"))
                if kind == "mock":
                    sd = out_dir / "samples"
                    dst = self.projects.dir(pid) / "samples"
                    shutil.rmtree(dst, ignore_errors=True)
                    if sd.exists():
                        shutil.copytree(sd, dst)
                self.projects.set_train(pid, status="done", message="Terminé", lora=lora["name"], step=int(settings["steps"]), finished=time.time())
            except TrainError as e:
                if str(e) == "cancelled":
                    self.projects.set_train(pid, status="cancelled", message="Entraînement annulé")
                else:
                    self.projects.set_train(pid, status="error", message=str(e))
            except Exception as e:  # noqa: BLE001
                self.projects.set_train(pid, status="error", message=f"Erreur inattendue : {e}")
