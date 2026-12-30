# NexaCore – Backend Package (`NexaCore_Backend`)

Production-style Python Flask REST API, telemetry collector, structured JSON logger, and controlled failure simulation engine for **NexaCore – Cloud Service Operations Portal** (LogSphere AWS Cloud Observability workload).

Can run **independently** as a headless REST API service or **integrated** with `NexaCore_Frontend` for the full web portal.

---

## Directory Structure

```text
backend/
├── app/
│   ├── __init__.py          # App factory, security headers, instrumentation, error handlers
│   ├── routes/
│   │   ├── main.py          # Renders ../frontend UI when present, JSON summary otherwise
│   │   ├── health.py        # GET /health and GET /ready
│   │   └── api.py           # Monitoring REST APIs & protected /api/test/*
│   ├── services/
│   │   └── monitoring.py    # Thread-safe telemetry & bounded CPU load runner
│   └── utils/
│       ├── logger.py        # CloudWatch-ready JSON logger + secret redaction
│       └── security.py      # Constant-time token auth, CSRF, input validation, headers
├── tests/
│   ├── __init__.py
│   └── test_app.py          # Automated backend & security tests
├── config.py
├── run.py
├── wsgi.py
├── requirements.txt
├── .env.example
└── README.md
```

---

## Local Setup & Execution (Ubuntu / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
# Edit .env and configure strong SECRET_KEY and DEMO_CONTROL_TOKEN:
python3 -c "import secrets; print(secrets.token_hex(32))"

export FLASK_ENV=development
python3 run.py
```

By default the backend binds to `http://127.0.0.1:5000`.

- If `../frontend/` exists (or `FRONTEND_DIR` points to it), `/` serves the full enterprise web UI.
- If extracted standalone without `frontend/`, `/` returns a clean JSON service descriptor while `/health`, `/ready`, and all `/api/*` endpoints work normally.

---

## Production Execution (Gunicorn)

```bash
export FLASK_ENV=production
gunicorn --workers 2 --threads 4 --bind 127.0.0.1:8000 wsgi:app
```

---

## Automated Testing

```bash
# With pytest
pytest -v

# Or Python standard library unittest
python3 -m unittest discover -s tests -v
```

---

## Controlled Failure Simulation Endpoints

All require `POST` and `X-Demo-Token: <DEMO_CONTROL_TOKEN>` (or `Authorization: Bearer <token>`). They fail closed with HTTP `503` when `DEMO_CONTROL_TOKEN` is unset.

- `POST /api/test/warning` — Emit a structured `WARNING` event
- `POST /api/test/error` — Emit `ERROR`/`CRITICAL` (`500`/`502`/`503`) without crashing the app
- `POST /api/test/cpu-load` — Run a bounded, single-flight SHA-256 workload (max `MAX_CPU_TEST_SECONDS`, intensity `0.1–0.9`)
