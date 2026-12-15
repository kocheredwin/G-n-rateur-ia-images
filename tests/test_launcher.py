import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "launcher"))
import launcher  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_steps_and_paths(tmp_path):
    steps = launcher.base_steps(ROOT, tmp_path)
    assert [s.label for s in steps][0].startswith("Téléchargement") and len(steps) == 3
    assert len(launcher.engine_steps(ROOT, tmp_path)) == 2
    assert "runtime" in str(launcher.venv_python(tmp_path))


def test_hash_changes_with_requirements(tmp_path):
    a = tmp_path / "r.txt"
    a.write_text("x")
    h1 = launcher.file_hash(a)
    a.write_text("y")
    assert launcher.file_hash(a) != h1


def test_sync_app_copies_package_without_pycache(tmp_path):
    launcher.sync_app(ROOT, tmp_path)
    dst = tmp_path / "app" / "studio_k2"
    assert (dst / "app.py").exists() and (dst / "web" / "index.html").exists()
    assert not list(dst.rglob("__pycache__"))


def test_dry_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("STUDIO_K2_INSTALL", str(tmp_path))
    assert launcher.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "installation nécessaire : True" in out and "PyTorch" in out


def test_recommend_drive_avoids_c_when_d_fits():
    drives = [{"root": "C:\\", "free_gb": 5.9}, {"root": "D:\\", "free_gb": 233.0}, {"root": "E:\\", "free_gb": 943.0}]
    assert launcher.recommend_drive(drives)["root"] == "E:\\"
    assert launcher.recommend_drive(drives[:2])["root"] == "D:\\"
    assert launcher.recommend_drive([{"root": "C:\\", "free_gb": 300.0}, {"root": "D:\\", "free_gb": 10.0}])["root"] == "C:\\"
    assert launcher.recommend_drive([]) is None
    assert str(launcher.install_dir_for("D:\\")).endswith("StudioK2")


def test_resolve_home_priority_and_pointer(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("STUDIO_K2_INSTALL", raising=False)
    assert launcher.resolve_home(None) is None  # rien de choisi : il faudra demander
    target = tmp_path / "disque_d" / "StudioK2"
    target.mkdir(parents=True)
    launcher.write_pointer(target)
    assert launcher.read_pointer() == target and launcher.resolve_home(None) == target
    assert launcher.resolve_home(str(tmp_path / "x")) == tmp_path / "x"
    monkeypatch.setenv("STUDIO_K2_INSTALL", str(tmp_path / "env"))
    assert launcher.resolve_home(None) == tmp_path / "env" / "StudioK2"


def test_apply_env_keeps_caches_on_chosen_dir(tmp_path):
    env = launcher.apply_env(tmp_path / "StudioK2")
    assert env["HF_HOME"].startswith(str(tmp_path)) and env["UV_CACHE_DIR"].startswith(str(tmp_path)) and Path(env["TEMP"]).is_dir()


def test_external_usb_never_recommended_and_stale_pointer_ignored(tmp_path, monkeypatch):
    drives = [{"root": "C:\\", "free_gb": 5.9}, {"root": "D:\\", "free_gb": 233.0}, {"root": "E:\\", "free_gb": 943.0, "usb": True}]
    assert launcher.recommend_drive(drives)["root"] == "D:\\"
    assert launcher.recommend_drive([drives[2]]) is None
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("STUDIO_K2_INSTALL", raising=False)
    inst = tmp_path / "StudioK2"
    inst.mkdir()
    launcher.write_pointer(inst)
    assert launcher.resolve_home(None) == inst
    inst.rmdir()  # l'utilisateur supprime le dossier d'installation
    assert launcher.read_pointer() is None and launcher.resolve_home(None) is None  # on redemande où installer
