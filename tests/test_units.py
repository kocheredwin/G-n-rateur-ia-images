import json
from pathlib import Path

from PIL import Image

from studio_k2 import edit
from studio_k2.config import PROFILES, Config, pick_profile
from studio_k2.lora.manager import slug, write_dummy_safetensors
from studio_k2.lora.presets import preset
from studio_k2.lora.trainer import TrainCtx, build_ai_toolkit_config, effective_settings


def test_pick_profile():
    assert pick_profile(15.9) == "16" and pick_profile(23.9) == "24" and pick_profile(31.8) == "32" and pick_profile(8.0) == "8" and pick_profile(None) == "16"


def test_config_editable_whitelist_and_persistence(tmp_path):
    c = Config(path=tmp_path / "c.json")
    assert c.update({"model.id": "a/b", "data_dir": "/etc"}) == ["model.id"]
    assert Config(path=tmp_path / "c.json").get("model.id") == "a/b"
    assert c.get("data_dir") == "data"


def test_outpaint_geometry():
    img = Image.new("RGB", (300, 200), (10, 20, 30))
    canvas, mask, off = edit.prepare_outpaint(img, 50, 0, 50, 30)
    assert canvas.size == mask.size and canvas.width % 16 == 0 and canvas.height % 16 == 0
    assert canvas.getpixel((off[0] + 5, off[1] + 5)) == (10, 20, 30)
    assert mask.getpixel((0, 0)) == 255 and mask.getpixel((off[0] + 100, off[1] + 100)) == 0


def test_normalize_size_clamps():
    w, h = edit.normalize_size(4000, 2000, 1536)
    assert max(w, h) <= 1536 and w % 16 == 0 and h % 16 == 0


def test_slug_and_dummy_safetensors(tmp_path):
    assert slug("Atom Visage !") == "atom-visage" and slug("???") == "lora"
    f = tmp_path / "x.safetensors"
    write_dummy_safetensors(f, {"a": 1})
    raw = f.read_bytes()
    n = int.from_bytes(raw[:8], "little")
    assert json.loads(raw[8:8 + n])["__metadata__"]["a"] == "1"


def test_presets_scale_with_vram():
    assert preset("character", "8")["resolution"] == 512
    assert preset("style", "24")["resolution"] == 1024
    assert preset("character", "16")["est_minutes"] >= 1


def test_ai_toolkit_config(tmp_path):
    cfg = Config(path=tmp_path / "c.json", overrides={"trainer": {"arch": "demo", "extra": {"train": {"steps": 5}}}})
    proj = {"id": "p", "name": "atom", "trigger": "atom", "kind": "character", "settings": {"steps": 900, "rank": 8}}
    ctx = TrainCtx(proj, Path("/d"), Path("/o"), effective_settings(proj), cfg, lambda **k: None, lambda: False)
    conf = build_ai_toolkit_config(ctx)
    p = conf["config"]["process"][0]
    assert p["trigger_word"] == "atom" and p["network"]["linear"] == 8 and p["model"]["arch"] == "demo"
    assert p["train"]["steps"] == 5  # fusion des réglages avancés
    json.dumps(conf)


def test_profile_6_go_and_model_presets():
    assert pick_profile(6.0) == "6" and pick_profile(5.9) == "6" and pick_profile(4.0) == "6" and pick_profile(8.0) == "8"
    from studio_k2.config import MODELS, model_patch

    k = Config(path=None, overrides={})  # défauts
    assert k.get("model.key") == "krea2" and k.get("generation.quality.guidance") == 0.0 and k.get("model.train_id") == "krea/Krea-2-Raw"
    p = model_patch("sdxl-fast")
    assert p["model.dtype"] == "float16" and p["generation.draft.steps"] == 1
    assert all(key in __import__("studio_k2.config", fromlist=["EDITABLE"]).EDITABLE for key in p)
    assert set(MODELS) == {"krea2", "sdxl-fast"}


def test_hf_token_setting_and_friendly_gated_error(tmp_path):
    from studio_k2.engines.diffusers_engine import friendly_error

    c = Config(path=tmp_path / "c.json")
    assert c.update({"hf.token": "hf_x"}) == ["hf.token"] and c.get("hf.token") == "hf_x"
    msg = friendly_error(Exception("401 Client Error. Cannot access gated repo for url https://huggingface.co/krea/Krea-2-Turbo/..."), "krea/Krea-2-Turbo")
    assert "Access Tokens" in msg and "SDXL rapide" in msg and "huggingface.co/krea/Krea-2-Turbo" in msg
    assert friendly_error(Exception("boom"), "x") == "boom"
