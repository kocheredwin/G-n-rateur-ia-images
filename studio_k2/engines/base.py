from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from PIL import Image


class Cancelled(Exception):
    pass


class EngineError(Exception):
    pass


@dataclass
class GenParams:
    prompt: str
    negative: str = ""
    width: int = 1024
    height: int = 1024
    steps: int = 8
    guidance: float = 1.0
    seed: int = 0
    loras: list = field(default_factory=list)  # [{"name","path","weight","mock"}]
    init_image: Image.Image | None = None
    mask: Image.Image | None = None
    strength: float = 0.9
    draft: bool = False


Progress = Callable[[int, int], None]


class Engine:
    name = "base"
    simulated = False

    def status(self) -> dict:
        return {"state": "ready", "error": None}

    def ensure_loaded(self) -> None:  # pragma: no cover - interface
        pass

    def unload(self) -> None:  # pragma: no cover - interface
        pass

    def generate(self, p: GenParams, progress: Progress) -> Image.Image:  # pragma: no cover - interface
        raise NotImplementedError
