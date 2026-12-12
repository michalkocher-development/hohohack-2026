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

uvicorn.run(create_app(), host=os.getenv("HOST", "127.0.0.1"),
            port=int(os.getenv("PROXY_PORT") or os.getenv("PORT") or "8100"))
