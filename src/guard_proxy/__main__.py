"""Uruchomienie: python -m guard_proxy. HOST (domyślnie 127.0.0.1), PORT (Railway) lub PROXY_PORT, domyślnie 8100."""
import os

import uvicorn
from dotenv import load_dotenv

load_dotenv()
try:
    import truststore

    truststore.inject_into_ssl()  # certyfikaty systemowe (Windows)
except ImportError:
    pass

from .app import create_app  # noqa: E402


def _serve(app, host, port):
    """HOST=:: -> jedno gniazdo IPv4+IPv6 (asyncio przy '::' daje tylko IPv6; Railway: publiczny ruch IPv4, prywatny IPv6)."""
    if host != "::":
        return uvicorn.run(app, host=host, port=port)
    import socket
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    s.bind(("::", port))
    uvicorn.Server(uvicorn.Config(app, host=host, port=port)).run(sockets=[s])


_serve(create_app(), os.getenv("HOST", "127.0.0.1"), int(os.getenv("PROXY_PORT") or os.getenv("PORT") or "8100"))
