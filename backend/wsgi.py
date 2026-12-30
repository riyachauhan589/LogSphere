"""Production WSGI entrypoint for Gunicorn on AWS EC2."""

from __future__ import annotations

import os

from app import create_app

app = create_app(os.getenv("FLASK_ENV", "production").strip().lower())
