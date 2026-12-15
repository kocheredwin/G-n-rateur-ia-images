import base64
import io
import time

from PIL import Image


def wait(client, jid, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("done", "error", "cancelled"):
            return j
        time.sleep(0.05)
    raise AssertionError("job timeout")


def png_bytes(w=300, h=200, color=(200, 80, 40)):
    b = io.BytesIO()
    Image.new("RGB", (w, h), color).save(b, "PNG")
    return b.getvalue()


def test_status_and_settings(client):
    s = client.get("/api/status").json()
    assert s["engine"] == "mock" and s["simulated"] and s["local"]
    assert s["profile"] in ("8", "12", "16", "24", "32")
    st = client.get("/api/settings").json()
    assert "model.id" in st["values"]
    r = client.put("/api/settings", json={"profile": "24", "evil.key": 1}).json()
    assert r["applied"] == ["profile"]
    assert client.get("/api/status").json()["profile"] == "24"


def test_generate_draft_and_quality(client):
    j = client.post("/api/generate", json={"prompt": "une girafe", "mode": "draft", "ratio": "16:9"}).json()
    j = wait(client, j["id"])
    assert j["status"] == "done" and len(j["images"]) == 1
    img = j["images"][0]
    assert img["mode"] == "draft" and img["width"] < 1024
    assert client.get(f"/api/images/{img['id']}/file").status_code == 200
    assert client.get(f"/api/images/{img['id']}/thumb").status_code == 200
    j2 = wait(client, client.post("/api/generate", json={"prompt": "x", "mode": "quality", "ratio": "1:1", "count": 3, "seed": 5}).json()["id"])
    assert len(j2["images"]) == 3 and j2["images"][0]["seed"] == 5
    assert client.get("/api/status").json()["last_duration"] is not None
    assert client.get("/api/gallery").json()["total"] == 4


def test_gallery_favorite_search_delete(client):
    j = wait(client, client.post("/api/generate", json={"prompt": "renard roux"}).json()["id"])
    iid = j["images"][0]["id"]
    assert client.post(f"/api/images/{iid}/favorite").json()["favorite"] is True
    assert client.get("/api/gallery", params={"q": "renard"}).json()["total"] == 1
    assert client.get("/api/gallery", params={"q": "zzz"}).json()["total"] == 0
    assert client.get("/api/gallery", params={"favorite": True}).json()["total"] == 1
    assert client.delete(f"/api/images/{iid}").json()["deleted"]
    assert client.get(f"/api/images/{iid}").status_code == 404


def test_inpaint_keeps_unmasked_pixels(client):
    up = client.post("/api/images/upload", files={"file": ("a.png", png_bytes(320, 192), "image/png")}).json()
    m = Image.new("L", (320, 192), 0)
    m.paste(255, (100, 60, 200, 140))
    b = io.BytesIO(); m.save(b, "PNG")
    mask = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    j = wait(client, client.post("/api/edit/inpaint", json={"image_id": up["id"], "mask": mask, "prompt": "un chapeau"}).json()["id"])
    assert j["status"] == "done", j
    out = Image.open(io.BytesIO(client.get(f"/api/images/{j['images'][0]['id']}/file").content)).convert("RGB")
    assert out.size == (320, 192)
    assert out.getpixel((5, 5)) == (200, 80, 40)  # hors masque : identique
    assert out.getpixel((150, 100)) != (200, 80, 40)  # dans le masque : régénéré


def test_inpaint_empty_mask_is_an_error(client):
    up = client.post("/api/images/upload", files={"file": ("a.png", png_bytes(), "image/png")}).json()
    m = io.BytesIO(); Image.new("L", (300, 200), 0).save(m, "PNG")
    j = wait(client, client.post("/api/edit/inpaint", json={"image_id": up["id"], "mask": base64.b64encode(m.getvalue()).decode()}).json()["id"])
    assert j["status"] == "error" and "zone" in j["error"]


def test_outpaint_and_upscale(client):
    up = client.post("/api/images/upload", files={"file": ("a.png", png_bytes(320, 192), "image/png")}).json()
    j = wait(client, client.post("/api/edit/outpaint", json={"image_id": up["id"], "left": 64, "right": 64}).json()["id"])
    assert j["status"] == "done"
    assert j["images"][0]["width"] == 448 and j["images"][0]["height"] == 192
    assert client.post("/api/edit/outpaint", json={"image_id": up["id"]}).status_code == 400
    j = wait(client, client.post("/api/edit/upscale", json={"image_id": up["id"], "factor": 2}).json()["id"])
    assert j["images"][0]["width"] == 640


def test_cancel_queued_job(client):
    a = client.post("/api/generate", json={"prompt": "a", "count": 4}).json()
    b = client.post("/api/generate", json={"prompt": "b"}).json()
    client.post(f"/api/jobs/{b['id']}/cancel")
    assert wait(client, b["id"])["status"] == "cancelled"
    wait(client, a["id"])


def test_lora_workflow_end_to_end(client):
    p = client.post("/api/lora/projects", json={"name": "Atom Visage", "kind": "character", "trigger": "atom"}).json()
    pid = p["id"]
    assert p["trigger"] == "atom" and p["settings"]["steps"] > 0
    for i in range(3):
        r = client.post(f"/api/lora/projects/{pid}/images", files=[("files", (f"p{i}.png", png_bytes(600 + i * 10, 800), "image/png"))]).json()
        assert not r["errors"]
    bad = client.post(f"/api/lora/projects/{pid}/images", files=[("files", ("x.txt", b"pas une image", "text/plain"))]).json()
    assert bad["errors"] and len(bad["project"]["images"]) == 3
    cap = client.post(f"/api/lora/projects/{pid}/autocaption").json()
    assert cap["captioned"] == 3 and all(i["caption"] for i in cap["project"]["images"])
    first = cap["project"]["images"][0]["file"]
    assert client.put(f"/api/lora/projects/{pid}/images/{first}/caption", json={"caption": "dans la rue"}).json()["ok"]
    client.patch(f"/api/lora/projects/{pid}", json={"settings": {**p["settings"], "steps": 600}})
    assert client.post(f"/api/lora/projects/{pid}/train").status_code == 200
    t0 = time.time()
    while time.time() - t0 < 30:
        t = client.get(f"/api/lora/projects/{pid}/train").json()
        if t["status"] in ("done", "error", "cancelled"):
            break
        time.sleep(0.1)
    assert t["status"] == "done", t
    assert t["lora"] == "atom-visage" and t["samples"]
    loras = client.get("/api/loras").json()
    assert loras[0]["name"] == "atom-visage" and loras[0]["trigger"] == "atom" and loras[0]["mock"] is True
    assert client.get(f"/api/lora/projects/{pid}/samples/{t['samples'][0]}").status_code == 200
    ds = (client.app.state.cfg.data_dir / "lora_projects" / pid / "dataset" / "img_00001.txt").read_text()
    assert ds == "atom, dans la rue"
    # la LoRA est utilisable pour générer
    j = wait(client, client.post("/api/generate", json={"prompt": "atom au café", "loras": [{"name": "atom-visage", "weight": 0.8}]}).json()["id"])
    assert j["status"] == "done" and j["images"][0]["loras"][0]["name"] == "atom-visage"
    assert client.delete("/api/loras/atom-visage").json()["deleted"]


def test_lora_needs_images_and_unknown_lora(client):
    p = client.post("/api/lora/projects", json={"name": "vide", "kind": "style"}).json()
    assert client.post(f"/api/lora/projects/{p['id']}/train").status_code == 409
    assert client.post("/api/lora/projects", json={"name": "x", "kind": "nimporte"}).status_code == 400
    j = wait(client, client.post("/api/generate", json={"prompt": "a", "loras": [{"name": "inconnue", "weight": 1}]}).json()["id"])
    assert j["status"] == "error" and "introuvable" in j["error"]


def test_switch_model_and_lora_compatibility(client):
    ms = client.get("/api/models").json()
    assert [m["key"] for m in ms] == ["krea2", "sdxl-fast"] and ms[0]["active"]
    assert client.post("/api/model", json={"key": "nope"}).status_code == 400
    assert client.post("/api/model", json={"key": "sdxl-fast"}).status_code == 200
    st = client.get("/api/settings").json()["values"]
    assert st["model.key"] == "sdxl-fast" and st["model.id"] == "stabilityai/sdxl-turbo" and st["generation.draft.steps"] == 1
    assert client.get("/api/status").json()["model"] == "SDXL rapide"
    # une LoRA entraînée pour Krea 2 n'est pas utilisable avec SDXL
    from studio_k2.lora.manager import LoraLibrary

    lib = LoraLibrary(client.app.state.cfg.loras_dir)
    (lib.dir / "kr.safetensors").write_bytes(b"x")
    (lib.dir / "kr.json").write_text('{"base": "krea2", "trigger": "kr", "kind": "style"}')
    l = [x for x in client.get("/api/loras").json() if x["name"] == "kr"][0]
    assert l["compatible"] is False
    j = client.post("/api/generate", json={"prompt": "a", "loras": [{"name": "kr", "weight": 1}]}).json()
    import time
    for _ in range(100):
        j = client.get(f"/api/jobs/{j['id']}").json()
        if j["status"] in ("done", "error"):
            break
        time.sleep(0.05)
    assert j["status"] == "error" and "autre modèle" in j["error"]
    client.post("/api/model", json={"key": "krea2"})
    assert [x for x in client.get("/api/loras").json() if x["name"] == "kr"][0]["compatible"] is True
