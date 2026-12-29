"""Entry point for a production server: AEC_AGENT=road-demo gunicorn aec_agent.web.wsgi:app"""
import logging
import os

import aec_agent  # noqa: F401  (adds the project-local packages)
from aec_agent.config import load

from .app import create_app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
app = create_app(load(agent=os.environ.get("AEC_AGENT") or None))
