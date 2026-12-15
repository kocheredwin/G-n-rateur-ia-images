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
