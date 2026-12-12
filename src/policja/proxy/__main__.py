import os

import uvicorn
from dotenv import load_dotenv

from .app import create_app

load_dotenv()

uvicorn.run(create_app(), host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PROXY_PORT", "8100")))
