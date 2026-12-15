"""Lance Studio K2 : serveur local + fenêtre native (pywebview / WebView2).
Si pywebview n'est pas disponible, ouvre le navigateur par défaut (mode de secours)."""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from .app import create_app
from .config import Config


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(cfg: Config, port: int) -> uvicorn.Server:
    server = uvicorn.Server(uvicorn.Config(create_app(cfg), host="127.0.0.1", port=port, log_level="warning", log_config=None))
    threading.Thread(target=server.run, daemon=True, name="uvicorn").start()
    for _ in range(200):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=1).read()
            return server
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    raise RuntimeError("Le moteur local n'a pas démarré.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="studio-k2")
    ap.add_argument("--browser", action="store_true", help="ouvrir dans le navigateur au lieu d'une fenêtre")
    ap.add_argument("--port", type=int, default=int(os.environ.get("STUDIO_K2_PORT") or 0))
    ap.add_argument("--headless", action="store_true", help="serveur seul, sans fenêtre ni navigateur (tests)")
    args = ap.parse_args(argv)
    for name in ("stdout", "stderr"):  # pythonw (pas de console) : sys.stdout vaut None
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115
    headless = args.headless or os.environ.get("STUDIO_K2_NOGUI") == "1"
    cfg = Config()
    port = args.port or free_port()
    server = start_server(cfg, port)
    url = f"http://127.0.0.1:{port}"
    try:
        if headless:
            while True:
                time.sleep(1)
        if not args.browser:
            try:
                import webview  # type: ignore

                webview.settings["ALLOW_DOWNLOADS"] = True
                webview.create_window("Studio K2", url, width=1360, height=860, min_size=(1000, 660), background_color="#121417")
                webview.start()
                return 0
            except ImportError:
                print("pywebview absent : ouverture dans le navigateur.", file=sys.stderr)
        webbrowser.open(url)
        print(f"Studio K2 tourne sur {url} (Ctrl+C pour arrêter)")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        return 0
    finally:
        server.should_exit = True


if __name__ == "__main__":
    raise SystemExit(main())
