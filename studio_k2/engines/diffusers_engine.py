"""Moteur réel basé sur 🤗 diffusers.

⚠️ Écrit sans GPU : non testé sur une vraie génération. Les points sensibles (identifiant du modèle,
classe de pipeline, quantification) sont isolés ici pour être ajustés facilement.
"""
from __future__ import annotations

import inspect
import threading

from PIL import Image

from ..config import MODELS, PROFILES, Config
from .base import Cancelled, Engine, EngineError, GenParams, Progress


def friendly_error(e: Exception, model: str) -> str:
    """Traduit les erreurs fréquentes de téléchargement en consignes claires."""
    t = str(e)
    low = t.lower()
    if "gated" in low or "restricted" in low or "401" in low or ("403" in low and "huggingface" in low):
        return (f"Le modèle « {model} » est protégé par Hugging Face. Pour y accéder : "
                "1) crée un compte gratuit sur huggingface.co ; "
                f"2) ouvre huggingface.co/{model} et accepte les conditions d'utilisation ; "
                "3) dans ton profil, Settings > Access Tokens, crée un jeton de type « Read » ; "
                "4) colle-le dans Réglages > Hugging Face de Studio K2. "
                "Ou choisis « SDXL rapide » dans l'onglet Créer, qui est ouvert à tous.")
    if "no space left" in low or "errno 28" in low:
        return "Plus de place sur le disque pendant le téléchargement du modèle. Libère de l'espace ou réinstalle sur un autre disque. Détail : " + t[:200]
    return t


class DiffusersEngine(Engine):
    name = "diffusers"
    simulated = False

    def __init__(self, cfg: Config, profile_key):
        self.cfg = cfg
        self.profile_key = profile_key  # callable -> "16"
        self.pipe = None
        self._derived: dict = {}
        self._loaded_loras: set[str] = set()
        self._lock = threading.Lock()
        self.state = "idle"
        self.error: str | None = None

    def status(self) -> dict:
        return {"state": self.state, "error": self.error}

    # -- chargement ---------------------------------------------------------------------------
    def _quant_config(self, torch, quantize: str):
        if quantize == "none":
            return None
        try:
            from diffusers import PipelineQuantizationConfig  # diffusers >= 0.34
        except ImportError:
            return None
        dtype = getattr(torch, self.cfg.get("model.dtype", "bfloat16"), torch.bfloat16)
        if quantize == "4bit":
            return PipelineQuantizationConfig(
                quant_backend="bitsandbytes_4bit",
                quant_kwargs={"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_compute_dtype": dtype},
                components_to_quantize=["transformer"],
            )
        return PipelineQuantizationConfig(
            quant_backend="bitsandbytes_8bit", quant_kwargs={"load_in_8bit": True}, components_to_quantize=["transformer"]
        )

    def ensure_loaded(self) -> None:
        with self._lock:
            if self.pipe is not None:
                return
            self.state, self.error = "loading", None
            try:
                import torch
                from diffusers import DiffusionPipeline

                if not torch.cuda.is_available():
                    raise EngineError("Aucun GPU CUDA détecté (torch.cuda.is_available() est faux).")
                src = self.cfg.get("model.path") or self.cfg.get("model.id")
                if not src:
                    raise EngineError("Aucun modèle configuré : renseigne « model.id » ou « model.path » dans les réglages.")
                prof = PROFILES[self.profile_key()]
                kwargs = {"torch_dtype": getattr(torch, self.cfg.get("model.dtype", "bfloat16"), torch.bfloat16)}
                quant = prof["quantize"] if self.cfg.get("model.quantize", "auto") == "auto" else self.cfg.get("model.quantize")
                qc = self._quant_config(torch, quant)
                if qc is not None:
                    kwargs["quantization_config"] = qc
                token = self.cfg.get("hf.token") or None
                if token:
                    kwargs["token"] = token
                pipe = DiffusionPipeline.from_pretrained(src, **kwargs)
                offload = prof["offload"]
                if offload == "sequential" and MODELS.get(self.cfg.get("model.key"), {}).get("max_offload") == "model":
                    offload = "model"  # modèle assez petit : le décharger par blocs serait inutilement lent
                if offload == "sequential":
                    pipe.enable_sequential_cpu_offload()
                elif offload == "model":
                    pipe.enable_model_cpu_offload()
                else:
                    pipe.to("cuda")
                self.pipe = pipe
                self._derived.clear()
                self._loaded_loras.clear()
                self.state = "ready"
            except Exception as e:  # noqa: BLE001
                msg = friendly_error(e, str(self.cfg.get("model.path") or self.cfg.get("model.id")))
                self.state, self.error = "error", msg
                raise EngineError(msg) from e

    def unload(self) -> None:
        with self._lock:
            self.pipe = None
            self._derived.clear()
            self._loaded_loras.clear()
            self.state = "idle"
            try:
                import gc

                import torch

                gc.collect()
                torch.cuda.empty_cache()
            except Exception:  # noqa: BLE001
                pass

    # -- LoRA ---------------------------------------------------------------------------------
    def _apply_loras(self, loras: list) -> None:
        pipe = self.pipe
        if not loras:
            try:
                pipe.disable_lora()
            except Exception:  # noqa: BLE001
                pass
            return
        names, weights = [], []
        for lo in loras:
            if lo["name"] not in self._loaded_loras:
                pipe.load_lora_weights(lo["path"], adapter_name=lo["name"])
                self._loaded_loras.add(lo["name"])
            names.append(lo["name"])
            weights.append(float(lo.get("weight", 1.0)))
        try:
            pipe.enable_lora()
        except Exception:  # noqa: BLE001
            pass
        pipe.set_adapters(names, adapter_weights=weights)

    def _variant(self, kind: str):
        if kind not in self._derived:
            from diffusers import AutoPipelineForImage2Image, AutoPipelineForInpainting

            cls = AutoPipelineForInpainting if kind == "inpaint" else AutoPipelineForImage2Image
            self._derived[kind] = cls.from_pipe(self.pipe)
        return self._derived[kind]

    # -- génération ---------------------------------------------------------------------------
    def generate(self, p: GenParams, progress: Progress) -> Image.Image:
        import torch

        self.ensure_loaded()
        self._apply_loras(p.loras)
        if p.mask is not None and p.init_image is not None:
            pipe, extra = self._variant("inpaint"), {"image": p.init_image, "mask_image": p.mask, "strength": p.strength}
        elif p.init_image is not None:
            pipe, extra = self._variant("img2img"), {"image": p.init_image, "strength": p.strength}
        else:
            pipe, extra = self.pipe, {}

        total = max(1, p.steps)

        def on_step(_pipe, step, _t, cb_kwargs):
            progress(min(total, step + 1), total)  # peut lever Cancelled
            return cb_kwargs

        kw = dict(
            prompt=p.prompt,
            width=p.width,
            height=p.height,
            num_inference_steps=p.steps,
            guidance_scale=p.guidance,
            generator=torch.Generator("cpu").manual_seed(int(p.seed)),
            callback_on_step_end=on_step,
            **extra,
        )
        params = inspect.signature(pipe.__call__).parameters
        if p.negative and "negative_prompt" in params:
            kw["negative_prompt"] = p.negative
        if "width" not in params:
            kw.pop("width", None), kw.pop("height", None)
        kw = {k: v for k, v in kw.items() if k in params}
        try:
            out = pipe(**kw)
        except Cancelled:
            raise
        finally:
            torch.cuda.empty_cache()
        return out.images[0]
