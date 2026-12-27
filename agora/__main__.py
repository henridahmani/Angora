"""Point d'entrée : `agora` (ou `python -m agora`)."""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import webbrowser

import uvicorn

from . import config


def _free_port(start: int) -> int:
    for port in range(start, start + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    return start


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agora",
        description="Agora : un hub local et en ligne pour faire dialoguer plusieurs IA.",
    )
    parser.add_argument("--host", default="127.0.0.1", help="adresse d'écoute (127.0.0.1 par défaut)")
    parser.add_argument("--port", type=int, default=None, help="port (choisi automatiquement si libre)")
    parser.add_argument("--data-dir", default=None, help="dossier de données (réglages, clés, projets)")
    parser.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    parser.add_argument("--reload", action="store_true", help="rechargement auto (développement)")
    args = parser.parse_args(argv)

    if args.data_dir:
        os.environ["AGORA_HOME"] = args.data_dir

    port = args.port or _free_port(8765)
    host = args.host
    display_host = "localhost" if config.is_loopback(host) else host
    url = f"http://{display_host}:{port}/"

    print()
    print("  🜂  Agora — le hub où les IA discutent ensemble")
    print(f"     Interface : {url}")
    print(f"     Données   : {os.environ.get('AGORA_HOME') or config.data_dir()}")
    if not config.is_loopback(host):
        print("  ⚠️  Écoute sur le réseau : Agora n'a pas de mot de passe par défaut.")
        print("      Place-le derrière un tunnel (Tailscale, Cloudflare) ou un reverse proxy protégé.")
    print()

    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    if args.reload:
        os.environ["AGORA_HOME"] = os.environ.get("AGORA_HOME") or str(config.data_dir())
        uvicorn.run("agora.api:app", host=host, port=port, reload=True, log_level="info")
        return 0

    from .api import create_app

    uvicorn.run(create_app(start_scheduler=True), host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
