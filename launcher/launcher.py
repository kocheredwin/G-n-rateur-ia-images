"""Lanceur de Studio K2 (compilé en StudioK2.exe).

Au premier démarrage il prépare tout dans %LOCALAPPDATA%\\StudioK2 :
  1. copie le code de l'application ;
  2. télécharge « uv » (un gestionnaire Python léger) ;
  3. crée un environnement Python isolé (uv télécharge Python lui-même) ;
  4. installe l'application, puis PyTorch (CUDA) et le moteur d'images.
Aux démarrages suivants il lance simplement l'application dans sa fenêtre.

⚠️ Écrit et compilé sans accès à Windows : à valider sur un vrai PC (voir README).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

APP = "StudioK2"
VERSION = "0.1.0"
UV_URL = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
TORCH_INDEX = "https://download.pytorch.org/whl/cu128"  # CUDA 12.8 : cartes RTX 20 à 50
PYTHON_VERSION = "3.12"
WIN = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

Log = Callable[[str], None]


def home() -> Path:
    base = os.environ.get("STUDIO_K2_INSTALL") or os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / APP


def resource_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def venv_python(h: Path, gui: bool = False) -> Path:
    if WIN:
        return h / "runtime" / "Scripts" / ("pythonw.exe" if gui else "python.exe")
    return h / "runtime" / "bin" / "python"


def uv_path(h: Path) -> Path:
    return h / "uv" / ("uv.exe" if WIN else "uv")


def file_hash(*paths: Path) -> str:
    m = hashlib.sha256(VERSION.encode())
    for p in paths:
        m.update(p.read_bytes() if p.exists() else b"")
    return m.hexdigest()[:16]


def load_state(h: Path) -> dict:
    try:
        return json.loads((h / "state.json").read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_state(h: Path, st: dict) -> None:
    (h / "state.json").write_text(json.dumps(st, indent=2), "utf-8")


def sync_app(res: Path, h: Path) -> None:
    dst = h / "app" / "studio_k2"
    shutil.rmtree(dst, ignore_errors=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(res / "studio_k2", dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


@dataclass
class Step:
    label: str
    run: Callable[[Log], None]


def run_cmd(cmd: list[str], log: Log, env: dict | None = None) -> None:
    log("> " + " ".join(str(c) for c in cmd))
    p = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=NO_WINDOW, env={**os.environ, **(env or {})})
    for line in p.stdout or []:
        log(line.rstrip())
    if p.wait() != 0:
        raise RuntimeError(f"Commande en échec (code {p.returncode}) : {cmd[0]}")


def download(url: str, dest: Path, log: Log) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    log(f"Téléchargement : {url}")
    last = [-1]

    def hook(blocks, bs, total):
        if total > 0:
            pct = int(blocks * bs * 100 / total)
            if pct != last[0] and pct % 10 == 0:
                last[0] = pct
                log(f"  {pct} %")

    urllib.request.urlretrieve(url, dest, hook)


def base_steps(res: Path, h: Path) -> list[Step]:
    uv, py = uv_path(h), venv_python(h)

    def get_uv(log: Log) -> None:
        if uv.exists():
            log("uv déjà présent.")
            return
        z = h / "uv" / "uv.zip"
        download(UV_URL, z, log)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(h / "uv")
        for cand in (h / "uv").rglob("uv.exe" if WIN else "uv"):
            if cand != uv:
                shutil.copy2(cand, uv)
            break
        z.unlink(missing_ok=True)

    def make_venv(log: Log) -> None:
        if py.exists():
            log("Environnement Python déjà présent.")
            return
        run_cmd([uv, "venv", h / "runtime", "--python", PYTHON_VERSION], log)

    def install_app(log: Log) -> None:
        run_cmd([uv, "pip", "install", "--python", py, "-r", res / "requirements.txt"], log)

    return [Step("Téléchargement de l'outil d'installation", get_uv), Step("Création de l'environnement Python", make_venv), Step("Installation de l'application", install_app)]


def engine_steps(res: Path, h: Path) -> list[Step]:
    uv, py = uv_path(h), venv_python(h)
    return [
        Step("Installation de PyTorch (CUDA), plusieurs Go : patience", lambda log: run_cmd([uv, "pip", "install", "--python", py, "torch", "torchvision", "--index-url", TORCH_INDEX], log)),
        Step("Installation du moteur d'images", lambda log: run_cmd([uv, "pip", "install", "--python", py, "-r", res / "requirements-engine.txt"], log)),
    ]


def launch_app(h: Path) -> None:
    env = {**os.environ, "STUDIO_K2_HOME": str(h), "PYTHONPATH": str(h / "app")}
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if WIN else 0
    subprocess.Popen([str(venv_python(h, gui=True)), "-m", "studio_k2"], cwd=str(h / "app"), env=env, creationflags=flags, close_fds=True)


# ---------------------------------------------------------------------------------------------
class ProgressUI:
    """Petite fenêtre de progression (tkinter). Sans tkinter : sortie console."""

    def __init__(self, title: str):
        self.q: queue.Queue = queue.Queue()
        try:
            import tkinter as tk
            from tkinter import ttk

            self.tk, self.ttk = tk, ttk
            self.root = tk.Tk()
            self.root.title(title)
            self.root.geometry("640x380")
            self.label = tk.Label(self.root, text="Préparation…", font=("Segoe UI", 11, "bold"), anchor="w")
            self.label.pack(fill="x", padx=14, pady=(14, 4))
            self.bar = ttk.Progressbar(self.root, mode="indeterminate")
            self.bar.pack(fill="x", padx=14)
            self.bar.start(12)
            self.text = tk.Text(self.root, height=14, bg="#111", fg="#ccc", font=("Consolas", 9), state="disabled")
            self.text.pack(fill="both", expand=True, padx=14, pady=14)
        except Exception:  # noqa: BLE001
            self.root = None

    def log(self, line: str) -> None:
        self.q.put(("log", line))

    def title(self, t: str) -> None:
        self.q.put(("title", t))

    def done(self) -> None:
        self.q.put(("done", ""))

    def pump(self) -> None:
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.text.configure(state="normal")
                    self.text.insert("end", val + "\n")
                    self.text.see("end")
                    self.text.configure(state="disabled")
                elif kind == "title":
                    self.label.configure(text=val)
                elif kind == "done":
                    self.root.destroy()
                    return
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def ask(self, title: str, msg: str) -> bool:
        from tkinter import messagebox

        return messagebox.askyesno(title, msg)


def install(res: Path, h: Path, st: dict, hb: str, he: str, want_engine: bool, ui: ProgressUI | None) -> None:
    def log(s: str) -> None:
        (ui.log(s) if ui and ui.root else print(s, flush=True))

    def title(s: str) -> None:
        (ui.title(s) if ui and ui.root else print("==", s, flush=True))

    if st.get("base") != hb:
        for s in base_steps(res, h):
            title(s.label)
            s.run(log)
        st["base"] = hb
        save_state(h, st)
    if want_engine and st.get("engine") != he and st.get("engine_skipped") != he:
        try:
            for s in engine_steps(res, h):
                title(s.label)
                s.run(log)
            st["engine"] = he
        except Exception as e:  # noqa: BLE001
            log(f"ERREUR : {e}")
            st["engine_error"] = str(e)
            st["engine_skipped"] = he  # ne pas réessayer à chaque démarrage ; --reinstall pour recommencer
        save_state(h, st)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reinstall", action="store_true", help="refaire l'installation du moteur")
    ap.add_argument("--demo", action="store_true", help="ne pas installer le moteur IA (mode démonstration)")
    ap.add_argument("--dry-run", action="store_true", help="afficher ce qui serait fait")
    a = ap.parse_args(argv)
    res, h = resource_dir(), home()
    h.mkdir(parents=True, exist_ok=True)
    hb = file_hash(res / "requirements.txt")
    he = file_hash(res / "requirements-engine.txt")
    st = {} if a.reinstall else load_state(h)
    if a.reinstall:
        st = {k: v for k, v in load_state(h).items() if k not in ("engine", "engine_skipped", "engine_error")}
    need = st.get("base") != hb or (not a.demo and st.get("engine") != he and st.get("engine_skipped") != he)
    if a.dry_run:
        print("Dossier :", h, "| installation nécessaire :", need)
        for s in (base_steps(res, h) if st.get("base") != hb else []) + ([] if a.demo else engine_steps(res, h)):
            print(" -", s.label)
        return 0
    if not a.dry_run:
        sync_app(res, h)
    if need:
        ui = ProgressUI("Studio K2 : première installation")
        err: list[BaseException] = []

        def work() -> None:
            try:
                install(res, h, st, hb, he, not a.demo, ui)
            except BaseException as e:  # noqa: BLE001
                err.append(e)
            finally:
                ui.done()

        t = threading.Thread(target=work, daemon=True)
        t.start()
        if ui.root:
            ui.pump()
            ui.root.mainloop()
        t.join()
        if err:
            msg = f"L'installation a échoué : {err[0]}"
            if ui.root:
                try:
                    from tkinter import Tk, messagebox

                    r = Tk()
                    r.withdraw()
                    messagebox.showerror("Studio K2", msg)
                except Exception:  # noqa: BLE001
                    pass
            print(msg, file=sys.stderr)
            return 1
        if st.get("engine_skipped") == he and st.get("engine") != he and ui.root:
            try:
                from tkinter import Tk, messagebox

                r = Tk()
                r.withdraw()
                messagebox.showwarning("Studio K2", "Le moteur d'images n'a pas pu être installé : Studio K2 démarre en mode démonstration.\n\nRelance « StudioK2.exe --reinstall » pour réessayer.\n\nDétail : " + str(st.get("engine_error", ""))[:300])
            except Exception:  # noqa: BLE001
                pass
    launch_app(h)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
