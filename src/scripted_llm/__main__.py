"""Start: python -m scripted_llm. HOST (domyślnie 127.0.0.1), SCRIPTED_PORT (domyślnie 8200)."""
import os

import uvicorn

from .app import create_app

uvicorn.run(create_app(), host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("SCRIPTED_PORT", "8200")))
