"""Command line: python -m enquiry_mail [serve | pair | mcp]"""
from __future__ import annotations

import argparse
import logging
import socket
import sys

from . import __version__, config, secrets


def main() -> int:
    p = argparse.ArgumentParser(prog="enquiry-mail", description="Checks enquiry emails and prepares replies. Runs on this computer only.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("command", nargs="?", default="serve", choices=["serve", "pair", "mcp"], help="serve: run the service (default). pair: show a code for the Chrome extension. mcp: run as an MCP server.")
    command = p.parse_args().command
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    # These write addresses, which hold sign-in codes and conversation ids.
    for name in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(name).setLevel(logging.ERROR)
    if command == "pair":
        return _pair()
    from .service import Service
    if command == "mcp":
        from .mcp_server import create_server
        create_server(Service()).run()
        return 0
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", config.PORT)) == 0:
            print(f"Enquiry Mail is already running, or another program uses port {config.PORT}.")
            return 1
    import uvicorn

    from .api import create_app
    service = Service()
    print(f"Enquiry Mail {__version__} is running on this computer. Keep this window open. Press Ctrl+C to stop.")
    if not secrets.get("pairing_token_hash"):
        _pair()
    uvicorn.run(create_app(service, config.PORT), host="127.0.0.1", port=config.PORT, log_level="warning", access_log=False, server_header=False, proxy_headers=False)
    return 0


def _pair() -> int:
    from .api import new_pairing_code
    code = new_pairing_code(config.data_dir())
    print(f"\n  Pairing code: {code[:4]} {code[4:]}\n\nType it in the extension's Settings within 10 minutes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
