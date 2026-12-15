"""Lanceur de Studio K2 (compilé en StudioK2.exe).

Au premier démarrage il demande sur quel disque installer (C: ou D:, espace libre affiché), puis prépare tout dans <disque>\\StudioK2 :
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


# Espace estimé (en Go) : moteur (Python + PyTorch + diffusers, cache d'installation compris) et modèles téléchargés à la première génération.
NEED_ENGINE_GB = 12
NEED_MODELS_GB = {"Krea 2": 25, "SDXL rapide": 7}


def log_file() -> Path:
    return pointer_file().parent / "launcher.log"


def flog(msg: str) -> None:
    """Journal du lanceur (le .exe n'a pas de console : c'est la seule trace en cas de souci)."""
    try:
        f = log_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        import time

        with f.open("a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg.rstrip() + "\n")
    except Exception:  # noqa: BLE001
        pass


def show_error(msg: str) -> None:
    """Boîte de dialogue Windows native (marche même si tkinter est cassé)."""
    flog("ERREUR : " + msg)
    if WIN and os.environ.get("STUDIO_K2_NOGUI") != "1":
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(0, msg, "Studio K2", 0x10)
            return
        except Exception:  # noqa: BLE001
            pass
    print(msg, file=sys.stderr)


def pointer_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / APP / "location.json"


def read_pointer() -> Path | None:
    """Dossier d'installation choisi lors d'un précédent lancement (petit fichier mémorisé, quelques octets)."""
    try:
        d = Path(json.loads(pointer_file().read_text("utf-8"))["dir"])
    except Exception:  # noqa: BLE001
        return None
    # Dossier supprimé ou disque absent (disque externe débranché…) : le choix n'est plus valable, on redemande.
    return d if d.anchor and Path(d.anchor).exists() and d.exists() else None


def write_pointer(d: Path) -> None:
    f = pointer_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"dir": str(d)}), "utf-8")


def usb_letters() -> set[str]:
    """Lettres des disques branchés en USB (disques externes), via PowerShell. Ensemble vide si indisponible."""
    if not WIN:
        return set()
    cmd = ("Get-Partition | Where-Object DriveLetter | ForEach-Object { $_.DriveLetter + ':' + (Get-Disk -Number $_.DiskNumber).BusType }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True, timeout=15, creationflags=NO_WINDOW).stdout
    except Exception:  # noqa: BLE001
        return set()
    return {line.split(":")[0].upper() for line in out.splitlines() if line.strip().upper().endswith(":USB")}


def volume_label(root: str) -> str:
    try:
        import ctypes

        buf = ctypes.create_unicode_buffer(261)
        ctypes.windll.kernel32.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0)
        return buf.value
    except Exception:  # noqa: BLE001
        return ""


def list_drives() -> list[dict]:
    """Disques fixes avec leur espace libre : [{'root': 'D:\\', 'free_gb': 233.0}]. Hors Windows : le dossier personnel."""
    out = []
    if WIN:
        import ctypes

        usb = usb_letters()
        for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            root = f"{letter}:\\"
            try:
                if os.path.exists(root) and ctypes.windll.kernel32.GetDriveTypeW(root) == 3:  # 3 = disque fixe
                    out.append({"root": root, "free_gb": round(shutil.disk_usage(root).free / 1e9, 1), "label": volume_label(root), "usb": letter in usb})
            except OSError:
                pass
    else:
        out.append({"root": str(Path.home()), "free_gb": round(shutil.disk_usage(Path.home()).free / 1e9, 1)})
    return out


def recommend_drive(drives: list[dict], need_gb: float = NEED_ENGINE_GB + max(NEED_MODELS_GB.values())) -> dict | None:
    """Le disque conseillé : celui qui a le plus de place, en évitant C: quand un autre convient. Jamais un disque externe (USB, lent)."""
    drives = [d for d in drives if not d.get("usb")]
    ok = [d for d in drives if d["free_gb"] >= need_gb]
    others = [d for d in ok if not d["root"].upper().startswith("C:")]
    pool = others or ok or sorted(drives, key=lambda d: -d["free_gb"])
    return max(pool, key=lambda d: d["free_gb"]) if pool else None


def install_dir_for(root: str) -> Path:
    return Path(root) / APP


def resolve_home(install_dir: str | None) -> Path | None:
    """Dossier d'installation sans rien demander : option --install-dir, variable STUDIO_K2_INSTALL, ou choix mémorisé. None = à demander."""
    if install_dir:
        return Path(install_dir)
    if os.environ.get("STUDIO_K2_INSTALL"):
        return home()
    return read_pointer()


def apply_env(h: Path) -> dict:
    """Garde tout sur le disque choisi : cache de modèles Hugging Face, cache de uv, dossiers temporaires."""
    env = {"HF_HOME": str(h / "models"), "UV_CACHE_DIR": str(h / "cache" / "uv"), "PIP_CACHE_DIR": str(h / "cache" / "pip"),
           "TEMP": str(h / "tmp"), "TMP": str(h / "tmp"), "TMPDIR": str(h / "tmp")}
    for v in env.values():
        Path(v).mkdir(parents=True, exist_ok=True)
    os.environ.update(env)
    return env


def choose_location(drives: list[dict]) -> Path | None:
    """Fenêtre « Où installer Studio K2 ? ». Renvoie le dossier choisi, ou None si l'utilisateur annule."""
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
    except Exception:  # noqa: BLE001
        rec = recommend_drive(drives)
        return install_dir_for(rec["root"]) if rec else None
    root = tk.Tk()
    root.title("Studio K2 : où l'installer ?")
    root.geometry("600x470")
    result: dict = {"dir": None}
    rec = recommend_drive(drives)
    var = tk.StringVar(value=rec["root"] if rec else "")
    custom = tk.StringVar(value="")
    total = NEED_ENGINE_GB + sum(NEED_MODELS_GB.values())
    tk.Label(root, text="Sur quel disque installer Studio K2 ?", font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x", padx=16, pady=(16, 4))
    tk.Label(root, justify="left", anchor="w", wraplength=560, fg="#444",
             text=f"Prévois environ {NEED_ENGINE_GB} Go pour le moteur, puis {NEED_MODELS_GB['Krea 2']} Go pour Krea 2 et {NEED_MODELS_GB['SDXL rapide']} Go pour SDXL rapide "
                  f"(téléchargés à la première génération) : {total} Go en tout. Tout reste dans le dossier choisi : rien n'est copié ailleurs.").pack(fill="x", padx=16)
    box = tk.Frame(root)
    box.pack(fill="x", padx=16, pady=10)
    for d in drives:
        low = d["free_gb"] < total
        name = f" « {d['label']} »" if d.get("label") else ""
        text = (f"Disque {d['root'][:2]}{name}   {d['free_gb']:.0f} Go libres" + ("   (conseillé)" if rec and d is rec else "")
                + ("   DISQUE EXTERNE USB : lent" if d.get("usb") else "") + ("   (place juste)" if low else ""))
        tk.Radiobutton(box, text=text, value=d["root"], variable=var, anchor="w", font=("Segoe UI", 10)).pack(fill="x", pady=2)
    row = tk.Frame(root)
    row.pack(fill="x", padx=16)

    def browse() -> None:
        p = filedialog.askdirectory(title="Choisir le dossier d'installation")
        if p:
            custom.set(str(Path(p) / APP))
            var.set("custom")
            lab.config(text="Dossier choisi : " + custom.get())

    tk.Button(row, text="Autre dossier…", command=browse).pack(side="left")
    lab = tk.Label(row, text="", anchor="w", fg="#444")
    lab.pack(side="left", padx=8)

    def ok() -> None:
        if var.get() == "custom":
            d = Path(custom.get())
        elif var.get():
            d = install_dir_for(var.get())
        else:
            messagebox.showinfo("Studio K2", "Choisis d'abord un disque dans la liste.")
            return
        sel = next((x for x in drives if x["root"] == var.get()), None)
        if sel and sel.get("usb") and not messagebox.askyesno("Studio K2", f"Le disque {sel['root'][:2]} est un disque externe USB : l'application et les modèles seront lents à charger, et rien ne marchera s'il est débranché.\n\nInstaller quand même ici ?"):
            return
        free = shutil.disk_usage(d.anchor or str(Path.home())).free / 1e9
        if free < NEED_ENGINE_GB + 3 and not messagebox.askyesno("Studio K2", f"Il ne reste que {free:.0f} Go sur ce disque : l'installation risque d'échouer. Continuer quand même ?"):
            return
        result["dir"] = d
        root.destroy()

    bar = tk.Frame(root)
    bar.pack(side="bottom", fill="x", padx=16, pady=16)
    tk.Button(bar, text="Annuler", command=root.destroy, width=12).pack(side="right", padx=(8, 0))
    tk.Button(bar, text="Installer ici", command=ok, width=14, default="active").pack(side="right")
    root.mainloop()
    return result["dir"]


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
    env = {**os.environ, **apply_env(h), "STUDIO_K2_HOME": str(h), "PYTHONPATH": str(h / "app")}
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if WIN else 0
    logf = open(h / "app.log", "w", encoding="utf-8", errors="replace")  # noqa: SIM115 - gardé ouvert par le processus fils
    flog(f"Lancement de l'application : {venv_python(h, gui=True)}")
    proc = subprocess.Popen([str(venv_python(h, gui=True)), "-m", "studio_k2"], cwd=str(h / "app"), env=env, creationflags=flags, close_fds=True,
                            stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    try:
        proc.wait(timeout=10)  # une application qui tourne ne se termine pas : si c'est le cas, elle a planté
    except subprocess.TimeoutExpired:
        return
    logf.flush()
    tail = (h / "app.log").read_text("utf-8", errors="replace")[-1500:].strip()
    show_error(f"Studio K2 s'est arrêté juste après son démarrage (code {proc.returncode}).\n\n{tail or 'Aucun message.'}\n\nJournal : {h / 'app.log'}")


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
        flog(s)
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
    ap.add_argument("--install-dir", help="dossier d'installation (sinon : choix mémorisé, ou fenêtre de choix du disque)")
    ap.add_argument("--choose-location", action="store_true", help="choisir de nouveau le disque d'installation")
    a = ap.parse_args(argv)
    res = resource_dir()
    h = None if a.choose_location else resolve_home(a.install_dir)
    if h is None:
        drives = list_drives()
        if a.dry_run:
            rec = recommend_drive(drives)
            h = install_dir_for(rec["root"]) if rec else home()
        else:
            flog(f"Disques détectés : {drives}")
            try:
                h = choose_location(drives)
            except Exception as e:  # noqa: BLE001 - fenêtre impossible : on prend le disque conseillé plutôt que d'échouer
                flog(f"Fenêtre de choix du disque impossible ({e!r}) : disque conseillé utilisé.")
                rec = recommend_drive(drives)
                h = install_dir_for(rec["root"]) if rec else home()
            flog(f"Dossier choisi : {h}")
            if h is None:
                print("Installation annulée.")
                return 0
            write_pointer(h)
    if not a.dry_run:
        h.mkdir(parents=True, exist_ok=True)
        apply_env(h)
    hb = file_hash(res / "requirements.txt")
    he = file_hash(res / "requirements-engine.txt")
    st = {} if a.reinstall else load_state(h)
    if a.reinstall:
        st = {k: v for k, v in load_state(h).items() if k not in ("engine", "engine_skipped", "engine_error")}
    flog(f"Dossier d'installation : {h}")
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
            show_error(f"L'installation a échoué : {err[0]}\n\nJournal : {log_file()}")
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


def safe_main() -> int:
    for name in ("stdout", "stderr"):  # exe sans console : sys.stdout vaut None
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    flog(f"--- Démarrage {APP} {VERSION} : {sys.argv[1:]}")
    try:
        return main()
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001
        import traceback

        tb = traceback.format_exc()
        flog(tb)
        show_error(f"Studio K2 n'a pas pu démarrer.\n\n{tb[-1500:]}\n\nJournal : {log_file()}")
        return 1


if __name__ == "__main__":
    raise SystemExit(safe_main())
