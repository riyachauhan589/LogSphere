"""Local development entrypoint for NexaCore."""

from __future__ import annotations

import os

from app import create_app

env_name = os.getenv("FLASK_ENV", "development").strip().lower()
app = create_app(env_name)

if __name__ == "__main__":
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "5000"))
    # Never enable Flask debug mode automatically in production
    debug_enabled = env_name == "development" and os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host=host, port=port, debug=debug_enabled, threaded=True)
