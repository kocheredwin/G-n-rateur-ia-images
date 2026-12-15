"""Lecture de la VRAM (NVML, puis nvidia-smi, puis torch). Retourne None sans GPU NVIDIA."""
from __future__ import annotations

import subprocess

GB = 1024 ** 3


def vram_info() -> dict | None:
    try:
        import pynvml  # type: ignore

        pynvml.nvmlInit()
        h = pynvml.nvmlDeviceGetHandleByIndex(0)
        m = pynvml.nvmlDeviceGetMemoryInfo(h)
        name = pynvml.nvmlDeviceGetName(h)
        if isinstance(name, bytes):
            name = name.decode()
        return {"used": m.used / GB, "total": m.total / GB, "name": name}
    except Exception:
        pass
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,name", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
        )
        if out.returncode == 0 and out.stdout.strip():
            used, total, name = [x.strip() for x in out.stdout.splitlines()[0].split(",", 2)]
            return {"used": float(used) / 1024, "total": float(total) / 1024, "name": name}
    except Exception:
        pass
    return None
